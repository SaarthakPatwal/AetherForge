"""Persistence boundary for validated run plans and agent assignments."""

from uuid import UUID, uuid4

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.task_assignment import TaskAssignment
from aetherforge_core.domain.task_plan import TaskPlan
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunRecord, UserRecord
from aetherforge_api.registry import select_available_agent_for_capabilities
from aetherforge_api.run_store import append_run_event
from aetherforge_api.task_store import (
    add_task_dependency,
    assign_task_to_agent,
    create_task,
)


def persist_run_plan(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    plan: TaskPlan,
) -> RunRecord:
    """Persist a plan, assign eligible agents, and start execution atomically.

    The caller owns commit or rollback. Agent matching is completed before any
    plan rows are written, so a missing capability cannot leave partial tasks.
    """
    run = session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            RunRecord.status == "planning",
            UserRecord.status == "active",
        )
        .with_for_update(of=RunRecord)
    )
    if run is None:
        raise ValueError("Planning run not found for owner.")
    if plan.objective_id != run.objective_id:
        raise ValueError("Task plan objective does not belong to the run.")

    agents_by_task: dict[UUID, AgentCard] = {}
    for task in plan.tasks:
        agent = select_available_agent_for_capabilities(
            session,
            task.required_capabilities,
        )
        if agent is None:
            run.status = "needs_investigation"
            session.flush()
            _append_event(
                session,
                run=run,
                event_type="run.needs_investigation",
                summary="No available agent matched every planned task capability.",
            )
            return run
        agents_by_task[task.id] = agent

    for task in plan.tasks:
        create_task(session, owner_id=owner_id, run_id=run_id, task=task)
    for dependency in plan.dependencies:
        add_task_dependency(
            session,
            owner_id=owner_id,
            run_id=run_id,
            dependency=dependency,
        )
    for task in plan.tasks:
        agent = agents_by_task[task.id]
        assign_task_to_agent(
            session,
            owner_id=owner_id,
            run_id=run_id,
            assignment=TaskAssignment(
                id=uuid4(),
                task_id=task.id,
                agent_id=agent.id,
                agent_version=agent.version,
            ),
        )

    run.status = "executing"
    session.flush()
    _append_event(
        session,
        run=run,
        event_type="run.execution_started",
        summary="The plan is recorded and eligible agents are assigned.",
    )
    return run


def fail_planning_run(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> bool:
    """Mark a claimed run for human investigation after planning fails."""
    run = session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            RunRecord.status == "planning",
            UserRecord.status == "active",
        )
        .with_for_update(of=RunRecord)
    )
    if run is None:
        return False

    run.status = "needs_investigation"
    session.flush()
    _append_event(
        session,
        run=run,
        event_type="run.planning_failed",
        summary="The planner could not produce a usable task plan.",
    )
    return True


def _append_event(
    session: Session,
    *,
    run: RunRecord,
    event_type: str,
    summary: str,
) -> None:
    """Append an event within the same caller-owned transaction."""
    event = append_run_event(
        session,
        run_id=run.id,
        owner_id=run.owner_id,
        event_type=event_type,
        summary=summary,
    )
    if event is None:
        raise RuntimeError("Run disappeared before its planning event could be recorded.")
