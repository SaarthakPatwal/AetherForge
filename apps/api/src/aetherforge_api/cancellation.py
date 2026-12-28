"""Transactional owner cancellation for persisted runs."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunRecord, UserRecord
from aetherforge_api.run_journal import cancel_open_work
from aetherforge_api.run_store import append_run_event


class CancellationConflict(ValueError):
    """A terminal run cannot be cancelled."""


def cancel_run(session: Session, *, owner_id: UUID, run_id: UUID) -> RunRecord | None:
    """Cancel outstanding work atomically; repeated cancellation is idempotent."""
    run = session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id, RunRecord.owner_id == owner_id, UserRecord.status == "active"
        )
        .with_for_update(of=RunRecord)
    )
    if run is None or run.status == "cancelled":
        return run
    if run.status in {"completed", "failed", "needs_investigation"}:
        raise CancellationConflict("This run has already ended.")
    cancel_open_work(session, run_id)
    run.status = "cancelled"
    run.ended_at = datetime.now(UTC)
    session.flush()
    append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type="run.cancelled",
        summary="The owner cancelled the run; the swarm was dissolved.",
    )
    return run
