"""Transaction-neutral operations for planning and assigning run tasks."""

from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_assignment import TaskAssignment
from aetherforge_core.domain.task_dependency import TaskDependency
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    AgentCardRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskDependencyRecord,
    TaskRecord,
    UserRecord,
)
from aetherforge_api.run_store import append_run_event


def create_task(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    task: Task,
) -> TaskRecord:
    """Add one task to an owned run without committing the transaction."""
    run = _get_owned_run(session, owner_id=owner_id, run_id=run_id, lock=True)
    if run is None:
        raise ValueError("Run not found for owner.")
    _require_mutable_run(run)
    if task.objective_id != run.objective_id:
        raise ValueError("Task objective does not belong to the run.")

    record = TaskRecord(
        id=task.id,
        run_id=run.id,
        objective_id=task.objective_id,
        title=task.title,
        description=task.description,
        required_capabilities=list(task.required_capabilities),
        status="pending",
        attempt_count=0,
        optional=task.optional,
        # Tasks of one plan share a transaction, whose own clock would not keep their order.
        created_at=datetime.now(UTC),
    )
    session.add(record)
    session.flush()
    _append_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="task.created",
        summary=f"Task created: {task.title} (needs {', '.join(task.required_capabilities)}).",
    )
    return record


def add_task_dependency(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    dependency: TaskDependency,
) -> TaskDependencyRecord:
    """Add a same-run dependency, rejecting edges that would create a cycle."""
    run = _get_owned_run(session, owner_id=owner_id, run_id=run_id, lock=True)
    if run is None:
        raise ValueError("Run not found for owner.")
    _require_mutable_run(run)

    dependent_task = session.get(TaskRecord, dependency.task_id)
    prerequisite_task = session.get(TaskRecord, dependency.depends_on_task_id)
    if (
        dependent_task is None
        or prerequisite_task is None
        or dependent_task.run_id != run_id
        or prerequisite_task.run_id != run_id
    ):
        raise ValueError("Both dependency tasks must belong to the run.")

    identity = (run_id, dependency.task_id, dependency.depends_on_task_id)
    existing = session.get(TaskDependencyRecord, identity)
    if existing is not None:
        return existing

    adjacency: defaultdict[UUID, set[UUID]] = defaultdict(set)
    existing_edges = session.scalars(
        select(TaskDependencyRecord).where(TaskDependencyRecord.run_id == run_id)
    ).all()
    for edge in existing_edges:
        adjacency[edge.task_id].add(edge.depends_on_task_id)

    if _has_path(adjacency, start=dependency.depends_on_task_id, target=dependency.task_id):
        raise ValueError("Task dependency would create a cycle.")

    record = TaskDependencyRecord(
        run_id=run_id,
        task_id=dependency.task_id,
        depends_on_task_id=dependency.depends_on_task_id,
    )
    session.add(record)
    session.flush()
    _append_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="task.dependency_added",
        summary="A task dependency was recorded.",
    )
    return record


def assign_task_to_agent(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    assignment: TaskAssignment,
    selection_reason: str = "",
    summary: str = "A registered agent version was assigned to a task.",
) -> TaskAssignmentRecord:
    """Assign a pending task to an active agent version with matching capabilities."""
    run = _get_owned_run(session, owner_id=owner_id, run_id=run_id, lock=True)
    if run is None:
        raise ValueError("Run not found for owner.")
    _require_mutable_run(run)

    task = session.scalar(
        select(TaskRecord)
        .where(TaskRecord.id == assignment.task_id, TaskRecord.run_id == run_id)
        .with_for_update(of=TaskRecord)
    )
    if task is None or task.status != "pending":
        raise ValueError("Pending task not found for run.")

    agent = session.scalar(
        select(AgentCardRecord).where(
            AgentCardRecord.id == assignment.agent_id,
            AgentCardRecord.version == assignment.agent_version,
            AgentCardRecord.active.is_(True),
            AgentCardRecord.availability == "available",
        )
    )
    if agent is None or agent.owner_id not in {None, owner_id}:
        raise ValueError("Available agent version not found.")
    if not set(task.required_capabilities).issubset(agent.capabilities):
        raise ValueError("Agent does not satisfy the task's required capabilities.")

    record = TaskAssignmentRecord(
        id=assignment.id,
        run_id=run_id,
        task_id=task.id,
        agent_id=agent.id,
        agent_version=agent.version,
        # A replacement must always sort after the agent it replaced.
        assigned_at=datetime.now(UTC),
        status="assigned",
        selection_reason=selection_reason,
    )
    task.status = "assigned"
    session.add(record)
    session.flush()
    _append_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="task.assigned",
        summary=summary,
    )
    return record


def list_run_tasks(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> tuple[TaskRecord, ...] | None:
    """List tasks for an owned run in stable creation order."""
    run = _get_owned_run(session, owner_id=owner_id, run_id=run_id, lock=False)
    if run is None:
        return None
    statement = (
        select(TaskRecord)
        .where(TaskRecord.run_id == run_id)
        .order_by(TaskRecord.created_at, TaskRecord.id)
    )
    return tuple(session.scalars(statement).all())


def _require_mutable_run(run: RunRecord) -> None:
    """Reject task planning changes after a run reaches a terminal state."""
    if run.status not in {"queued", "planning", "executing"}:
        raise ValueError("Tasks cannot be changed on a run in its current state.")


def _get_owned_run(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    lock: bool,
) -> RunRecord | None:
    """Load an active owner's run, optionally locking it for workflow changes."""
    statement = (
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            UserRecord.status == "active",
        )
    )
    if lock:
        statement = statement.with_for_update(of=RunRecord)
    return session.scalar(statement)


def _append_event(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    event_type: str,
    summary: str,
) -> None:
    """Append a concise run event inside the caller's transaction."""
    event = append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type=event_type,
        summary=summary,
    )
    if event is None:
        raise RuntimeError("Owned run disappeared before its event could be recorded.")


def _has_path(adjacency: dict[UUID, set[UUID]], *, start: UUID, target: UUID) -> bool:
    """Check whether the dependency graph has a path from start to target."""
    pending = [start]
    visited: set[UUID] = set()
    while pending:
        current = pending.pop()
        if current == target:
            return True
        if current in visited:
            continue
        visited.add(current)
        pending.extend(adjacency[current] - visited)
    return False
