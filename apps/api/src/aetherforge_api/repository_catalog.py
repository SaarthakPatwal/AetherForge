"""Read operations for repositories in the controlled local demo catalog."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RepositoryRecord, UserRecord


def list_active_repositories(
    session: Session, *, owner_subject: str
) -> tuple[RepositoryRecord, ...]:
    """List active repositories owned by the active configured demo identity."""
    statement = (
        select(RepositoryRecord)
        .join(UserRecord, RepositoryRecord.owner_id == UserRecord.id)
        .where(
            UserRecord.provider_subject == owner_subject,
            UserRecord.status == "active",
            RepositoryRecord.status == "active",
        )
        .order_by(RepositoryRecord.display_name, RepositoryRecord.id)
    )
    return tuple(session.scalars(statement).all())


def get_active_repository(
    session: Session,
    repository_id: UUID,
    *,
    owner_subject: str,
) -> RepositoryRecord | None:
    """Get one active repository only when it belongs to the active demo identity."""
    statement = (
        select(RepositoryRecord)
        .join(UserRecord, RepositoryRecord.owner_id == UserRecord.id)
        .where(
            RepositoryRecord.id == repository_id,
            RepositoryRecord.status == "active",
            UserRecord.provider_subject == owner_subject,
            UserRecord.status == "active",
        )
    )
    return session.scalar(statement)
