"""PostgreSQL-backed tests for the trusted demo repository seed workflow."""

from uuid import uuid4

import pytest
from aetherforge_api.models import RepositoryRecord, UserRecord
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.settings import AllowedGitHubRepository
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session


def allowlisted_repository(
    provider_repo_id: str,
    display_name: str = "AetherForge Demo",
    default_ref: str = "main",
) -> AllowedGitHubRepository:
    """Build validated administrator configuration for a public GitHub repo."""
    return AllowedGitHubRepository(
        provider_repo_id=provider_repo_id,
        display_name=display_name,
        default_ref=default_ref,
    )


def test_seed_creates_demo_owner_and_allowlisted_repository(db_session: Session) -> None:
    configured_repository = allowlisted_repository("123456789")

    count = seed_demo_repositories(
        db_session,
        owner_subject="local-demo-test",
        repositories=[configured_repository],
    )

    owner = db_session.scalar(
        select(UserRecord).where(UserRecord.provider_subject == "local-demo-test")
    )
    assert owner is not None
    repository = db_session.scalar(
        select(RepositoryRecord).where(
            RepositoryRecord.provider_repo_id == "123456789",
            RepositoryRecord.owner_id == owner.id,
        )
    )

    assert count == 1
    assert repository is not None
    assert repository.display_name == "AetherForge Demo"
    assert repository.source_type == "github"
    assert repository.status == "active"


def test_seed_is_idempotent_and_updates_existing_metadata(db_session: Session) -> None:
    initial = allowlisted_repository("234567890", display_name="Old Name")
    updated = allowlisted_repository(
        "234567890",
        display_name="New Name",
        default_ref="stable",
    )

    seed_demo_repositories(
        db_session,
        owner_subject="local-demo-test",
        repositories=[initial],
    )
    seed_demo_repositories(
        db_session,
        owner_subject="local-demo-test",
        repositories=[updated],
    )

    repositories = db_session.scalars(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == "234567890")
    ).all()

    assert len(repositories) == 1
    assert repositories[0].display_name == "New Name"
    assert repositories[0].default_ref == "stable"
    assert repositories[0].status == "active"


def test_seed_deactivates_repositories_removed_from_allowlist(db_session: Session) -> None:
    first = allowlisted_repository("345678901", display_name="First")
    second = allowlisted_repository("456789012", display_name="Second")
    seed_demo_repositories(
        db_session,
        owner_subject="local-demo-test",
        repositories=[first, second],
    )

    seed_demo_repositories(
        db_session,
        owner_subject="local-demo-test",
        repositories=[first],
    )

    second_record = db_session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == "456789012")
    )
    assert second_record is not None
    assert second_record.status == "inactive"


def test_seed_always_offers_bundled_cases_without_a_github_allowlist(db_session: Session) -> None:
    subject = f"bundled-{uuid4()}"
    for _ in range(2):
        seed_demo_repositories(db_session, owner_subject=subject, repositories=[])
    records = db_session.scalars(
        select(RepositoryRecord).join(UserRecord).where(UserRecord.provider_subject == subject)
    ).all()
    assert [(item.source_type, item.status) for item in records] == [("bundled", "active")]


def test_seed_rejects_duplicate_allowlists(db_session: Session) -> None:
    duplicate = allowlisted_repository("567890123")
    with pytest.raises(ValueError, match="IDs must be unique"):
        seed_demo_repositories(
            db_session,
            owner_subject="local-demo-test",
            repositories=[duplicate, duplicate],
        )


def test_allowlist_config_rejects_path_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AllowedGitHubRepository.model_validate(
            {
                "provider_repo_id": "678901234",
                "display_name": "Demo",
                "local_path": "C:/Users/example/repository",
            }
        )
