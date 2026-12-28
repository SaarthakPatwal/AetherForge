"""HTTP integration tests for the read-only repository catalog endpoints."""

from typing import Any, Protocol
from uuid import uuid4

from aetherforge_api.models import RepositoryRecord
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.settings import AllowedGitHubRepository, settings
from sqlalchemy import select
from sqlalchemy.orm import Session


class JsonResponse(Protocol):
    """The part of an HTTP response asserted by these tests."""

    status_code: int

    def json(self) -> Any: ...


class RepositoryTestClient(Protocol):
    """The GET request interface needed by the repository route tests."""

    def get(self, url: str) -> JsonResponse: ...


def configured_repository(provider_repo_id: str, name: str) -> AllowedGitHubRepository:
    """Build trusted repository configuration for a route test."""
    return AllowedGitHubRepository(provider_repo_id=provider_repo_id, display_name=name)


def test_list_repositories_returns_only_active_demo_owner_records(
    api_client: RepositoryTestClient,
    db_session: Session,
) -> None:
    first = configured_repository("789012345", "AetherForge")
    removed = configured_repository("890123456", "Removed Demo")
    seed_demo_repositories(
        db_session,
        owner_subject=settings.demo_owner_subject,
        repositories=[first, removed],
    )
    seed_demo_repositories(
        db_session,
        owner_subject=settings.demo_owner_subject,
        repositories=[first],
    )
    seed_demo_repositories(
        db_session,
        owner_subject="another-demo-owner",
        repositories=[configured_repository("901234567", "Other Owner")],
    )

    response = api_client.get("/api/v1/repositories")

    assert response.status_code == 200
    # The bundled offline cases are always offered next to the GitHub allowlist.
    bundled = [item for item in response.json() if item["source_type"] == "bundled"]
    assert len(bundled) == 1
    assert [item for item in response.json() if item not in bundled] == [
        {
            "id": str(
                db_session.scalar(
                    select(RepositoryRecord.id).where(
                        RepositoryRecord.provider_repo_id == "789012345"
                    )
                )
            ),
            "display_name": "AetherForge",
            "source_type": "github",
            "default_ref": "main",
        }
    ]


def test_get_repository_returns_safe_metadata_by_opaque_id(
    api_client: RepositoryTestClient,
    db_session: Session,
) -> None:
    seed_demo_repositories(
        db_session,
        owner_subject=settings.demo_owner_subject,
        repositories=[configured_repository("912345678", "AetherForge Demo")],
    )
    repository = db_session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == "912345678")
    )
    assert repository is not None

    response = api_client.get(f"/api/v1/repositories/{repository.id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": str(repository.id),
        "display_name": "AetherForge Demo",
        "source_type": "github",
        "default_ref": "main",
    }
    assert "provider_repo_id" not in response.json()


def test_get_repository_hides_missing_inactive_and_other_owner_records(
    api_client: RepositoryTestClient,
    db_session: Session,
) -> None:
    seed_demo_repositories(
        db_session,
        owner_subject=settings.demo_owner_subject,
        repositories=[configured_repository("923456789", "Inactive Demo")],
    )
    inactive_repository = db_session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == "923456789")
    )
    assert inactive_repository is not None
    inactive_repository.status = "inactive"
    seed_demo_repositories(
        db_session,
        owner_subject="another-demo-owner",
        repositories=[configured_repository("934567890", "Private To Other Owner")],
    )
    other_owner_repository = db_session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == "934567890")
    )
    assert other_owner_repository is not None

    inactive_response = api_client.get(f"/api/v1/repositories/{inactive_repository.id}")
    other_owner_response = api_client.get(f"/api/v1/repositories/{other_owner_repository.id}")
    missing_response = api_client.get(f"/api/v1/repositories/{uuid4()}")

    for response in (inactive_response, other_owner_response, missing_response):
        assert response.status_code == 404
        assert response.json() == {
            "code": "not_found",
            "message": "Repository not found.",
        }


def test_repository_routes_return_structured_422_for_invalid_uuid(
    api_client: RepositoryTestClient,
) -> None:
    response = api_client.get("/api/v1/repositories/not-a-uuid")

    assert response.status_code == 422
    assert response.json() == {
        "code": "validation_error",
        "message": "Request validation failed.",
    }
