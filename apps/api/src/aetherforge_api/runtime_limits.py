"""Durable timeout transitions for the local worker."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunRecord, UserRecord
from aetherforge_api.run_journal import cancel_open_work
from aetherforge_api.run_store import append_run_event


def recover_overdue_worker_run(
    session: Session, *, owner_id: UUID | None = None, now: datetime | None = None
) -> bool:
    """Fail one overdue active run after a worker restart.

    An expired run is never re-executed: an external operation may have completed
    immediately before its worker stopped. Its evidence remains for investigation.
    """
    cutoff = now or datetime.now(UTC)
    statement = (
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            UserRecord.status == "active",
            RunRecord.status.in_(["planning", "executing"]),
            RunRecord.worker_deadline_at.is_not(None),
            RunRecord.worker_deadline_at <= cutoff,
        )
        .order_by(RunRecord.worker_deadline_at, RunRecord.id)
        .limit(1)
        .with_for_update(skip_locked=True, of=RunRecord)
    )
    if owner_id is not None:
        statement = statement.where(RunRecord.owner_id == owner_id)
    run = session.scalar(statement)
    if run is None:
        return False
    return expire_worker_run(session, owner_id=run.owner_id, run_id=run.id)


def expire_worker_run(session: Session, *, owner_id: UUID, run_id: UUID) -> bool:
    """End active worker work without overwriting cancellation or human decisions."""
    run = session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id, RunRecord.owner_id == owner_id, UserRecord.status == "active"
        )
        .with_for_update(of=RunRecord)
    )
    if run is None or run.status not in {"planning", "executing"}:
        return False
    cancel_open_work(session, run_id)
    run.status = "failed"
    run.ended_at = datetime.now(UTC)
    session.flush()
    event = append_run_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="run.timed_out",
        summary="The worker exceeded the run duration limit; the swarm was dissolved.",
    )
    if event is None:
        raise RuntimeError("Run disappeared before its timeout event was recorded.")
    return True
