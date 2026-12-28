"""Owner-scoped reads of unapplied patch proposals."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import PatchProposalRecord, RunRecord, UserRecord


def list_run_patch_proposals(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> tuple[PatchProposalRecord, ...] | None:
    """List proposals for an active owner's run, or hide the run with ``None``."""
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
        select(PatchProposalRecord)
        .where(PatchProposalRecord.run_id == run_id)
        .order_by(PatchProposalRecord.created_at, PatchProposalRecord.id)
    )
    return tuple(session.scalars(statement).all())
