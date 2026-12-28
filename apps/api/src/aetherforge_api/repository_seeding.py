"""Trusted seed workflow for administrator-allowlisted public repositories."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RepositoryRecord, UserRecord
from aetherforge_api.repository_inspection import BUNDLED_REPOSITORY_ID
from aetherforge_api.settings import AllowedGitHubRepository


def seed_demo_repositories(
    session: Session,
    *,
    owner_subject: str,
    repositories: Sequence[AllowedGitHubRepository],
) -> int:
    """Synchronize the local demo owner's repository rows with the trusted allowlist.

    Removed entries become inactive. The caller owns the transaction and must
    commit or roll back. This workflow stores provider IDs and display metadata
    only; it does not clone repositories or accept client-supplied paths.
    """
    normalized_subject = owner_subject.strip()
    if not normalized_subject:
        raise ValueError("Demo owner subject must not be blank.")
    repository_ids = [repository.provider_repo_id for repository in repositories]
    if len(repository_ids) != len(set(repository_ids)):
        raise ValueError("Allowlisted GitHub repository IDs must be unique.")

    owner = session.scalar(
        select(UserRecord).where(UserRecord.provider_subject == normalized_subject)
    )
    if owner is None:
        owner = UserRecord(provider_subject=normalized_subject)
        session.add(owner)
        session.flush()

    existing_records = session.scalars(
        select(RepositoryRecord).where(RepositoryRecord.owner_id == owner.id)
    ).all()
    existing_by_provider_id = {
        record.provider_repo_id: record
        for record in existing_records
        if record.source_type == "github"
    }
    allowlisted_ids = set(repository_ids)

    for repository in repositories:
        record = existing_by_provider_id.get(repository.provider_repo_id)
        if record is None:
            record = RepositoryRecord(
                owner_id=owner.id,
                source_type="github",
                provider_repo_id=repository.provider_repo_id,
                display_name=repository.display_name,
                default_ref=repository.default_ref,
                status="active",
            )
            session.add(record)
            continue

        record.display_name = repository.display_name
        record.default_ref = repository.default_ref
        record.status = "active"

    bundled = next((item for item in existing_records if item.source_type == "bundled"), None)
    if bundled is None:
        session.add(
            RepositoryRecord(
                owner_id=owner.id,
                source_type="bundled",
                provider_repo_id=BUNDLED_REPOSITORY_ID,
                display_name="Bundled repair cases (offline)",
                default_ref="bundled",
                status="active",
            )
        )
    else:
        bundled.status = "active"

    for record in existing_records:
        if record.source_type != "bundled" and record.provider_repo_id not in allowlisted_ids:
            record.status = "inactive"

    session.flush()
    return len(repositories)
