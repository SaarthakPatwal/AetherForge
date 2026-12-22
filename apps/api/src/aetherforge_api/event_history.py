"""Bounded, resumable reads of persisted run events."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunEventRecord
from aetherforge_api.run_store import get_run


def read_event_page(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    after_sequence: int = 0,
    limit: int = 100,
) -> tuple[RunEventRecord, ...] | None:
    """Return ascending events strictly after the cursor for an active owner."""
    if after_sequence < 0 or not 1 <= limit <= 100:
        raise ValueError("Invalid event cursor or page size.")
    if get_run(session, owner_id=owner_id, run_id=run_id) is None:
        return None
    return tuple(
        session.scalars(
            select(RunEventRecord)
            .where(RunEventRecord.run_id == run_id, RunEventRecord.sequence > after_sequence)
            .order_by(RunEventRecord.sequence)
            .limit(limit)
        ).all()
    )
