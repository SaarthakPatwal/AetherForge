"""Owner-scoped read operations for persisted evidence references."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import EvidenceRecord, RunRecord, UserRecord


def list_run_evidence(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> tuple[EvidenceRecord, ...] | None:
    """List evidence for an active owner's run, or return ``None`` if hidden."""
    owned_run_id = session.scalar(
        select(RunRecord.id)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            UserRecord.status == "active",
        )
    )
    if owned_run_id is None:
        return None

    statement = (
        select(EvidenceRecord)
        .where(EvidenceRecord.run_id == run_id)
        .order_by(EvidenceRecord.created_at, EvidenceRecord.id)
    )
    return tuple(session.scalars(statement).all())
