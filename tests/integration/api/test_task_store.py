"""PostgreSQL integration tests for transaction-neutral task operations."""

from uuid import UUID, uuid4

import pytest
from aetherforge_api.models import (
    AgentCardRecord,
    RepositoryRecord,
    RunEventRecord,
    RunRecord,
    TaskDependencyRecord,
    UserRecord,
)
from aetherforge_api.registry import register_agent
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import create_run
from aetherforge_api.settings import AllowedGitHubRepository
from aetherforge_api.task_store import (
    add_task_dependency,
    assign_task_to_agent,
    create_task,
)
from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_assignment import TaskAssignment
from aetherforge_core.domain.task_dependency import TaskDependency
from sqlalchemy import select
from sqlalchemy.orm import Session


def create_owned_run(session: Session, owner_subject: str) -> tuple[UUID, RunRecord]:
    """Seed an owned repository and create its queued run."""
    seed_demo_repositories(
        session,
        owner_subject=owner_subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=f"{uuid4().int % 1_000_000_000:09d}",
                display_name="Task-store test repository",
            )
        ],
    )
    owner = session.scalar(select(UserRecord).where(UserRecord.provider_subject == owner_subject))
    repository = (
        session.scalar(select(RepositoryRecord).where(RepositoryRecord.owner_id == owner.id))
        if owner is not None
        else None
    )
    assert owner is not None
    assert repository is not None
    run = create_run(
        session,
        owner_id=owner.id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository.id,
            description="Plan a repair using specialized tasks.",
        ),
        limits=RunLimits(max_duration_seconds=600, max_retries=2, max_tool_calls=30),
    )
    return owner.id, run


def task_contract(objective_id: UUID, title: str = "Inspect failing behavior") -> Task:
    """Build a valid inspect task for the supplied run objective."""
    return Task(
        id=uuid4(),
        objective_id=objective_id,
        title=title,
        description="Find the failing case and report relevant code evidence.",
        required_capabilities=("python.inspect",),
    )


def register_test_agent(
    session: Session,
    *,
    version: str = "1.0.0",
    capabilities: tuple[str, ...] = ("python.inspect",),
) -> AgentCard:
    """Register and return an active test agent card."""
    agent = AgentCard(
        id=uuid4(),
        name=f"Test Agent {uuid4().hex[:8]}",
        version=version,
        capabilities=capabilities,
        allowed_tools=("pytest",),
    )
    register_agent(session, agent)
    return agent


def test_create_task_persists_and_records_run_event(db_session: Session) -> None:
    owner_id, run = create_owned_run(db_session, "task-store-owner")
    task = task_contract(run.objective_id)

    record = create_task(db_session, owner_id=owner_id, run_id=run.id, task=task)

    assert record.id == task.id
    assert record.run_id == run.id
    assert record.objective_id == run.objective_id
    assert record.status == "pending"
    events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert [event.event_type for event in events] == ["run.queued", "task.created"]
    assert db_session.in_transaction()


def test_create_task_rejects_unowned_or_mismatched_run_objective(
    db_session: Session,
) -> None:
    owner_id, run = create_owned_run(db_session, "task-owner-one")
    other_owner_id, other_run = create_owned_run(db_session, "task-owner-two")

    with pytest.raises(ValueError, match="Task objective does not belong to the run"):
        create_task(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            task=task_contract(other_run.objective_id),
        )

    with pytest.raises(ValueError, match="Run not found for owner"):
        create_task(
            db_session,
            owner_id=other_owner_id,
            run_id=run.id,
            task=task_contract(run.objective_id),
        )


def test_task_dependencies_are_idempotent_and_cycle_checked(db_session: Session) -> None:
    owner_id, run = create_owned_run(db_session, "dependency-store-owner")
    first = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id, "First analysis"),
    )
    second = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id, "Second analysis"),
    )
    third = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id, "Final review"),
    )

    second_after_first = add_task_dependency(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        dependency=TaskDependency(second.id, first.id),
    )
    second_after_duplicate = add_task_dependency(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        dependency=TaskDependency(second.id, first.id),
    )
    add_task_dependency(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        dependency=TaskDependency(third.id, second.id),
    )

    assert second_after_first is second_after_duplicate
    with pytest.raises(ValueError, match="would create a cycle"):
        add_task_dependency(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            dependency=TaskDependency(first.id, third.id),
        )

    edges = db_session.scalars(
        select(TaskDependencyRecord).where(TaskDependencyRecord.run_id == run.id)
    ).all()
    assert len(edges) == 2


def test_task_dependency_rejects_task_from_another_run(db_session: Session) -> None:
    owner_id, first_run = create_owned_run(db_session, "dependency-same-owner")
    other_owner_id, second_run = create_owned_run(db_session, "dependency-other-owner")
    first_task = create_task(
        db_session,
        owner_id=owner_id,
        run_id=first_run.id,
        task=task_contract(first_run.objective_id, "First run task"),
    )
    second_task = create_task(
        db_session,
        owner_id=other_owner_id,
        run_id=second_run.id,
        task=task_contract(second_run.objective_id, "Second run task"),
    )

    with pytest.raises(ValueError, match="Both dependency tasks must belong to the run"):
        add_task_dependency(
            db_session,
            owner_id=owner_id,
            run_id=first_run.id,
            dependency=TaskDependency(first_task.id, second_task.id),
        )


def test_assignment_requires_active_agent_with_all_task_capabilities(
    db_session: Session,
) -> None:
    owner_id, run = create_owned_run(db_session, "assignment-store-owner")
    task = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=Task(
            id=uuid4(),
            objective_id=run.objective_id,
            title="Implement and inspect",
            description="Implement the repair and verify its focused tests.",
            required_capabilities=("python.inspect", "python.repair"),
        ),
    )
    agent = register_test_agent(
        db_session,
        version="2.3.0",
        capabilities=("python.inspect", "python.repair", "python.review"),
    )
    assignment = TaskAssignment(
        id=uuid4(),
        task_id=task.id,
        agent_id=agent.id,
        agent_version=agent.version,
    )

    record = assign_task_to_agent(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        assignment=assignment,
    )

    assert record.id == assignment.id
    assert record.status == "assigned"
    assert record.agent_version == "2.3.0"
    assert task.status == "assigned"
    events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert events[-1].event_type == "task.assigned"


def test_assignment_rejects_capability_mismatch_and_unavailable_agent(
    db_session: Session,
) -> None:
    owner_id, run = create_owned_run(db_session, "assignment-validation-owner")
    task = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id),
    )
    insufficient_agent = register_test_agent(db_session, capabilities=("python.review",))
    with pytest.raises(ValueError, match="does not satisfy"):
        assign_task_to_agent(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            assignment=TaskAssignment(
                uuid4(), task.id, insufficient_agent.id, insufficient_agent.version
            ),
        )

    unavailable_agent = register_test_agent(db_session)
    stored_agent = db_session.get(AgentCardRecord, unavailable_agent.id)
    assert stored_agent is not None
    stored_agent.active = False
    with pytest.raises(ValueError, match="Available agent version not found"):
        assign_task_to_agent(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            assignment=TaskAssignment(
                uuid4(), task.id, unavailable_agent.id, unavailable_agent.version
            ),
        )


def test_assignment_does_not_allow_a_second_active_assignment(db_session: Session) -> None:
    owner_id, run = create_owned_run(db_session, "assignment-once-owner")
    task = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id),
    )
    agent = register_test_agent(db_session)

    assign_task_to_agent(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        assignment=TaskAssignment(uuid4(), task.id, agent.id, agent.version),
    )
    with pytest.raises(ValueError, match="Pending task not found"):
        assign_task_to_agent(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            assignment=TaskAssignment(uuid4(), task.id, agent.id, agent.version),
        )


def test_task_operations_reject_terminal_runs(db_session: Session) -> None:
    owner_id, run = create_owned_run(db_session, "terminal-run-owner")
    first = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id, "First task"),
    )
    second = create_task(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        task=task_contract(run.objective_id, "Second task"),
    )
    agent = register_test_agent(db_session)
    run.status = "completed"
    db_session.flush()

    with pytest.raises(ValueError, match="current state"):
        create_task(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            task=task_contract(run.objective_id, "Late task"),
        )
    with pytest.raises(ValueError, match="current state"):
        add_task_dependency(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            dependency=TaskDependency(first.id, second.id),
        )
    with pytest.raises(ValueError, match="current state"):
        assign_task_to_agent(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            assignment=TaskAssignment(uuid4(), first.id, agent.id, agent.version),
        )
