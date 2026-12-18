"""HTTP integration tests for owner-scoped run task inspection."""

from typing import Any, Protocol
from uuid import UUID, uuid4

from aetherforge_api.models import RepositoryRecord, UserRecord
from aetherforge_api.registry import register_agent
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import create_run
from aetherforge_api.settings import AllowedGitHubRepository, settings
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


class JsonResponse(Protocol):
    """The response fields asserted by the route tests."""

    status_code: int

    def json(self) -> Any: ...


class TaskRouteClient(Protocol):
    """The GET request operation used in task route tests."""

    def get(self, url: str) -> JsonResponse: ...


def create_owned_run(session: Session, owner_subject: str) -> tuple[UUID, UUID, UUID]:
    """Seed a repository and create a run for one owner."""
    seed_demo_repositories(
        session,
        owner_subject=owner_subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=f"{uuid4().int % 1_000_000_000:09d}",
                display_name="Task route test repository",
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
            description="Inspect and repair parser behavior.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )
    return owner.id, run.id, run.objective_id


def create_task_record(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    objective_id: UUID,
    title: str,
) -> UUID:
    """Create one test task and return its identifier."""
    task = Task(
        id=uuid4(),
        objective_id=objective_id,
        title=title,
        description=f"Inspect the {title.lower()} behavior.",
        required_capabilities=("python.inspect",),
    )
    return create_task(session, owner_id=owner_id, run_id=run_id, task=task).id


def test_list_run_tasks_includes_dependencies_and_agent_version(
    api_client: TaskRouteClient,
    db_session: Session,
) -> None:
    owner_id, run_id, objective_id = create_owned_run(
        db_session,
        settings.demo_owner_subject,
    )
    prerequisite_id = create_task_record(
        db_session,
        owner_id=owner_id,
        run_id=run_id,
        objective_id=objective_id,
        title="Inspect parser input",
    )
    dependent_id = create_task_record(
        db_session,
        owner_id=owner_id,
        run_id=run_id,
        objective_id=objective_id,
        title="Inspect parser output",
    )
    add_task_dependency(
        db_session,
        owner_id=owner_id,
        run_id=run_id,
        dependency=TaskDependency(dependent_id, prerequisite_id),
    )
    agent = AgentCard(
        id=uuid4(),
        name="Task Route Inspection Agent",
        version="4.2.0",
        capabilities=("python.inspect",),
        allowed_tools=("pytest",),
    )
    register_agent(db_session, agent)
    assign_task_to_agent(
        db_session,
        owner_id=owner_id,
        run_id=run_id,
        assignment=TaskAssignment(uuid4(), dependent_id, agent.id, agent.version),
    )

    response = api_client.get(f"/api/v1/runs/{run_id}/tasks")

    assert response.status_code == 200
    records = {item["id"]: item for item in response.json()}
    prerequisite = records[str(prerequisite_id)]
    dependent = records[str(dependent_id)]
    assert prerequisite["status"] == "pending"
    assert prerequisite["dependencies"] == []
    assert dependent["dependencies"] == [str(prerequisite_id)]
    assert dependent["status"] == "assigned"
    assert dependent["assignments"][0]["agent_id"] == str(agent.id)
    assert dependent["assignments"][0]["agent_version"] == "4.2.0"


def test_list_run_tasks_returns_empty_for_run_without_tasks(
    api_client: TaskRouteClient,
    db_session: Session,
) -> None:
    _, run_id, _ = create_owned_run(db_session, settings.demo_owner_subject)

    response = api_client.get(f"/api/v1/runs/{run_id}/tasks")

    assert response.status_code == 200
    assert response.json() == []


def test_list_run_tasks_hides_missing_and_other_owner_runs(
    api_client: TaskRouteClient,
    db_session: Session,
) -> None:
    _, _, _ = create_owned_run(db_session, settings.demo_owner_subject)
    _, other_run_id, _ = create_owned_run(db_session, "different-task-route-owner")

    response = api_client.get(f"/api/v1/runs/{other_run_id}/tasks")
    missing_response = api_client.get(f"/api/v1/runs/{uuid4()}/tasks")

    for result in (response, missing_response):
        assert result.status_code == 404
        assert result.json() == {"code": "not_found", "message": "Run not found."}


def test_task_route_rejects_invalid_run_uuid(api_client: TaskRouteClient) -> None:
    response = api_client.get("/api/v1/runs/not-a-uuid/tasks")

    assert response.status_code == 422
    assert response.json() == {
        "code": "validation_error",
        "message": "Request validation failed.",
    }
