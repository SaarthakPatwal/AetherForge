"""PostgreSQL integration tests for task, assignment, and dependency models."""

from uuid import UUID, uuid4

import pytest
from aetherforge_api.models import (
    RepositoryRecord,
    TaskAssignmentRecord,
    TaskDependencyRecord,
    TaskRecord,
    UserRecord,
)
from aetherforge_api.registry import register_agent
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import create_run
from aetherforge_api.settings import AllowedGitHubRepository
from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def create_test_run(session: Session, owner_subject: str) -> tuple[UUID, UUID]:
    """Seed one repository and create a persisted run for task relationships."""
    seed_demo_repositories(
        session,
        owner_subject=owner_subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=f"{uuid4().int % 1_000_000_000:09d}",
                display_name="Task persistence test repository",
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
            description="Decompose a repair objective into tasks.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )
    return run.id, run.objective_id


def task_for_run(run_id: UUID, objective_id: UUID) -> TaskRecord:
    """Build a valid pending task belonging to a persisted run objective."""
    return TaskRecord(
        run_id=run_id,
        objective_id=objective_id,
        title="Inspect parser behavior",
        description="Locate the failing parser case and gather evidence.",
        required_capabilities=["python.inspect"],
    )


def test_task_persists_for_its_run_objective(db_session: Session) -> None:
    run_id, objective_id = create_test_run(db_session, "task-owner")
    task = task_for_run(run_id, objective_id)
    db_session.add(task)
    db_session.flush()

    assert task.id is not None
    assert task.run_id == run_id
    assert task.objective_id == objective_id
    assert task.status == "pending"
    assert task.attempt_count == 0
    assert task.required_capabilities == ["python.inspect"]


def test_task_rejects_objective_from_a_different_run(db_session: Session) -> None:
    first_run_id, _ = create_test_run(db_session, "task-owner-one")
    _, other_objective_id = create_test_run(db_session, "task-owner-two")
    db_session.add(task_for_run(first_run_id, other_objective_id))

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_task_assignment_pins_a_registered_agent_version(db_session: Session) -> None:
    run_id, objective_id = create_test_run(db_session, "assignment-owner")
    task = task_for_run(run_id, objective_id)
    db_session.add(task)
    db_session.flush()
    agent = AgentCard(
        id=uuid4(),
        name="Python Inspection Agent",
        version="1.2.0",
        capabilities=("python.inspect",),
        allowed_tools=("pytest",),
    )
    register_agent(db_session, agent)
    assignment = TaskAssignmentRecord(
        run_id=run_id,
        task_id=task.id,
        agent_id=agent.id,
        agent_version=agent.version,
    )
    db_session.add(assignment)
    db_session.flush()

    assert assignment.status == "assigned"
    assert assignment.task_id == task.id
    assert assignment.agent_id == agent.id
    assert assignment.agent_version == "1.2.0"


def test_task_assignment_rejects_unregistered_agent_version(db_session: Session) -> None:
    run_id, objective_id = create_test_run(db_session, "assignment-version-owner")
    task = task_for_run(run_id, objective_id)
    db_session.add(task)
    db_session.flush()
    agent = AgentCard(
        id=uuid4(),
        name="Python Inspection Agent",
        version="1.2.0",
        capabilities=("python.inspect",),
        allowed_tools=("pytest",),
    )
    register_agent(db_session, agent)
    db_session.add(
        TaskAssignmentRecord(
            run_id=run_id,
            task_id=task.id,
            agent_id=agent.id,
            agent_version="9.9.9",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_task_dependency_persists_for_tasks_in_the_same_run(db_session: Session) -> None:
    run_id, objective_id = create_test_run(db_session, "dependency-owner")
    first = task_for_run(run_id, objective_id)
    second = task_for_run(run_id, objective_id)
    second.title = "Review parser behavior"
    db_session.add_all([first, second])
    db_session.flush()
    dependency = TaskDependencyRecord(
        run_id=run_id,
        task_id=second.id,
        depends_on_task_id=first.id,
    )
    db_session.add(dependency)
    db_session.flush()

    assert dependency.run_id == run_id
    assert dependency.task_id == second.id
    assert dependency.depends_on_task_id == first.id


def test_task_dependency_rejects_cross_run_edges(db_session: Session) -> None:
    first_run_id, first_objective_id = create_test_run(db_session, "dependency-owner-one")
    second_run_id, second_objective_id = create_test_run(db_session, "dependency-owner-two")
    first = task_for_run(first_run_id, first_objective_id)
    second = task_for_run(second_run_id, second_objective_id)
    db_session.add_all([first, second])
    db_session.flush()
    db_session.add(
        TaskDependencyRecord(
            run_id=first_run_id,
            task_id=first.id,
            depends_on_task_id=second.id,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_task_dependency_rejects_self_edge(db_session: Session) -> None:
    run_id, objective_id = create_test_run(db_session, "dependency-self-owner")
    task = task_for_run(run_id, objective_id)
    db_session.add(task)
    db_session.flush()
    db_session.add(
        TaskDependencyRecord(
            run_id=run_id,
            task_id=task.id,
            depends_on_task_id=task.id,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()
