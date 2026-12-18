"""HTTP integration tests for run submission and read endpoints."""

from typing import Any, Protocol
from uuid import UUID, uuid4

import pytest
from aetherforge_api.models import RepositoryRecord, RunRecord, UserRecord
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import append_run_event, create_run
from aetherforge_api.settings import AllowedGitHubRepository, settings
from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from sqlalchemy import select
from sqlalchemy.orm import Session


class JsonResponse(Protocol):
    """The response fields used in these route tests."""

    status_code: int

    def json(self) -> Any: ...


class RunTestClient(Protocol):
    """The HTTP methods used by the run route tests."""

    def get(
        self,
        url: str,
        *,
        params: dict[str, int] | None = None,
    ) -> JsonResponse: ...

    def post(self, url: str, *, json: dict[str, object]) -> JsonResponse: ...


def seed_demo_repository(
    session: Session,
    *,
    provider_repo_id: str,
    owner_subject: str | None = None,
    display_name: str = "AetherForge Test Repository",
) -> tuple[UUID, UUID]:
    """Seed an active demo repository and return its owner and repository IDs."""
    subject = owner_subject or settings.demo_owner_subject
    seed_demo_repositories(
        session,
        owner_subject=subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=provider_repo_id,
                display_name=display_name,
            )
        ],
    )
    owner = session.scalar(select(UserRecord).where(UserRecord.provider_subject == subject))
    repository = session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == provider_repo_id)
    )
    assert owner is not None
    assert repository is not None
    return owner.id, repository.id


def create_test_run(
    session: Session,
    *,
    owner_id: UUID,
    repository_id: UUID,
    objective_text: str,
) -> RunRecord:
    """Create a run through the transaction-neutral persistence operation."""
    return create_run(
        session,
        owner_id=owner_id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository_id,
            description=objective_text,
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )


def valid_run_request(repository_id: UUID) -> dict[str, object]:
    """Build a valid run request body."""
    return {
        "repository_id": str(repository_id),
        "objective": "  Fix the parser regression.  ",
        "limits": {
            "max_duration_seconds": 600,
            "max_retries": 2,
            "max_tool_calls": 20,
        },
    }


def test_create_run_returns_created_run_and_persists_initial_event(
    api_client: RunTestClient,
    db_session: Session,
) -> None:
    _, repository_id = seed_demo_repository(db_session, provider_repo_id="701123456")

    response = api_client.post("/api/v1/runs", json=valid_run_request(repository_id))

    assert response.status_code == 201
    payload = response.json()
    assert payload["repository_id"] == str(repository_id)
    assert payload["objective"] == "Fix the parser regression."
    assert payload["status"] == "queued"
    assert payload["max_duration_seconds"] == 600
    assert payload["max_retries"] == 2
    assert payload["max_tool_calls"] == 20
    assert payload["base_revision"] is None
    assert len(payload["id"]) == 36
    assert len(payload["objective_id"]) == 36
    events_response = api_client.get(f"/api/v1/runs/{payload['id']}/events")
    assert events_response.status_code == 200
    assert events_response.json()[0]["event_type"] == "run.queued"


def test_create_run_rejects_other_owner_repository(
    api_client: RunTestClient,
    db_session: Session,
) -> None:
    _, repository_id = seed_demo_repository(
        db_session,
        provider_repo_id="702123456",
        owner_subject="another-api-owner",
    )

    response = api_client.post("/api/v1/runs", json=valid_run_request(repository_id))

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "Repository not found."}


def test_list_runs_is_owner_scoped_and_paginated(
    api_client: RunTestClient,
    db_session: Session,
) -> None:
    owner_id, repository_id = seed_demo_repository(db_session, provider_repo_id="703123456")
    first = create_test_run(
        db_session,
        owner_id=owner_id,
        repository_id=repository_id,
        objective_text="First run.",
    )
    second = create_test_run(
        db_session,
        owner_id=owner_id,
        repository_id=repository_id,
        objective_text="Second run.",
    )
    other_owner_id, other_repository_id = seed_demo_repository(
        db_session,
        provider_repo_id="704123456",
        owner_subject="different-api-owner",
    )
    create_test_run(
        db_session,
        owner_id=other_owner_id,
        repository_id=other_repository_id,
        objective_text="Other owner's run.",
    )

    response = api_client.get("/api/v1/runs", params={"limit": 1, "offset": 0})
    next_response = api_client.get("/api/v1/runs", params={"limit": 1, "offset": 1})

    assert response.status_code == 200
    returned_ids = {response.json()[0]["id"], next_response.json()[0]["id"]}
    assert returned_ids == {str(first.id), str(second.id)}


def test_get_run_returns_owned_run_and_hides_other_owner_run(
    api_client: RunTestClient,
    db_session: Session,
) -> None:
    owner_id, repository_id = seed_demo_repository(db_session, provider_repo_id="705123456")
    run = create_test_run(
        db_session,
        owner_id=owner_id,
        repository_id=repository_id,
        objective_text="Get my run.",
    )
    other_owner_id, other_repository_id = seed_demo_repository(
        db_session,
        provider_repo_id="715123456",
        owner_subject="hidden-run-owner",
    )
    hidden_run = create_test_run(
        db_session,
        owner_id=other_owner_id,
        repository_id=other_repository_id,
        objective_text="Do not reveal this run.",
    )

    own_response = api_client.get(f"/api/v1/runs/{run.id}")
    hidden_response = api_client.get(f"/api/v1/runs/{hidden_run.id}")

    assert own_response.status_code == 200
    assert own_response.json()["id"] == str(run.id)
    assert hidden_response.status_code == 404
    assert hidden_response.json() == {"code": "not_found", "message": "Run not found."}


def test_run_event_route_returns_sequence_order_and_scoped_404(
    api_client: RunTestClient,
    db_session: Session,
) -> None:
    owner_id, repository_id = seed_demo_repository(db_session, provider_repo_id="706123456")
    run = create_test_run(
        db_session,
        owner_id=owner_id,
        repository_id=repository_id,
        objective_text="Read run events.",
    )
    append_run_event(
        db_session,
        run_id=run.id,
        owner_id=owner_id,
        event_type="task.created",
        summary="Analysis task created.",
    )

    response = api_client.get(f"/api/v1/runs/{run.id}/events")

    assert response.status_code == 200
    assert [event["sequence"] for event in response.json()] == [1, 2]
    assert response.json()[1]["summary"] == "Analysis task created."
    assert (
        api_client.get(
            f"/api/v1/runs/{UUID('cccccccc-cccc-4ccc-8ccc-cccccccccccc')}/events"
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "request_body",
    [
        {"objective": "   "},
        {
            "limits": {
                "max_duration_seconds": 3601,
                "max_retries": 0,
                "max_tool_calls": 1,
            }
        },
        {"owner_id": "client-must-not-choose-owner"},
    ],
)
def test_run_submission_rejects_invalid_or_extra_fields(
    api_client: RunTestClient,
    db_session: Session,
    request_body: dict[str, object],
) -> None:
    _, repository_id = seed_demo_repository(db_session, provider_repo_id="707123456")
    body = valid_run_request(repository_id)
    body.update(request_body)

    response = api_client.post("/api/v1/runs", json=body)

    assert response.status_code == 422
    assert response.json() == {
        "code": "validation_error",
        "message": "Request validation failed.",
    }


def test_run_routes_validate_uuid_and_pagination(
    api_client: RunTestClient,
) -> None:
    invalid_uuid = api_client.get("/api/v1/runs/not-a-uuid")
    invalid_limit = api_client.get("/api/v1/runs", params={"limit": 101})

    assert invalid_uuid.status_code == 422
    assert invalid_limit.status_code == 422
