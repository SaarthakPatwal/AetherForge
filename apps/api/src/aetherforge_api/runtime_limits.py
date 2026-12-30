"""Durable timeout, interruption, and recovery transitions for the worker."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    RunEventRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskRecord,
    UserRecord,
)
from aetherforge_api.run_journal import cancel_open_work
from aetherforge_api.run_store import append_run_event

HEARTBEAT_SECONDS = 10.0
# A worker that stayed silent for this long is treated as gone.
STALE_SECONDS = 45
# A hosted worker needs a minute or two to start.
QUEUE_PATIENCE_SECONDS = 180
# A run that keeps taking its worker down must not do so for ever.
MAX_RESUMES = 3
_TIMED_OUT = "The worker exceeded the run duration limit; the swarm was dissolved."


def recover_interrupted_run(
    session: Session, *, owner_id: UUID | None = None, now: datetime | None = None
) -> RunRecord | None:
    """Take over one run whose worker is gone, or close it if its time is used up.

    The caller continues the returned run unless its status is ``failed``. Time in which
    no worker was alive does not count against the run's limit.
    """
    now = now or datetime.now(UTC)
    silent_since = now - timedelta(seconds=STALE_SECONDS)
    statement = (
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            UserRecord.status == "active",
            RunRecord.status.in_(["planning", "executing"]),
            or_(
                RunRecord.worker_deadline_at <= now,
                RunRecord.worker_seen_at <= silent_since,
                # Released on purpose, for example by Ctrl+C.
                RunRecord.worker_seen_at.is_not(None) & RunRecord.worker_token.is_(None),
            ),
        )
        .order_by(RunRecord.worker_deadline_at, RunRecord.id)
        .limit(1)
        .with_for_update(skip_locked=True, of=RunRecord)
    )
    if owner_id is not None:
        statement = statement.where(RunRecord.owner_id == owner_id)
    run = session.scalar(statement)
    if run is None:
        return None
    seen, deadline = run.worker_seen_at, run.worker_deadline_at
    gone = seen is not None and (run.worker_token is None or seen <= silent_since)
    if not gone or seen is None or deadline is None or deadline <= seen:
        expire_worker_run(session, owner_id=run.owner_id, run_id=run.id)
        return run
    resumes = session.scalar(
        select(func.count())
        .select_from(RunEventRecord)
        .where(RunEventRecord.run_id == run.id, RunEventRecord.event_type == "run.resumed")
    )
    if (resumes or 0) >= MAX_RESUMES:
        expire_worker_run(
            session,
            owner_id=run.owner_id,
            run_id=run.id,
            summary=f"The run was interrupted more than {MAX_RESUMES} times and was closed.",
        )
        return run
    _reopen_unfinished_work(session, run.id)
    run.worker_token = uuid4()
    run.worker_seen_at = now
    run.worker_deadline_at = now + (deadline - seen)
    finished = session.scalar(
        select(func.count())
        .select_from(TaskRecord)
        .where(TaskRecord.run_id == run.id, TaskRecord.status == "completed")
    )
    session.flush()
    append_run_event(
        session,
        run_id=run.id,
        owner_id=run.owner_id,
        event_type="run.resumed",
        summary="The worker stopped unexpectedly. Another one continued this run and kept "
        f"{finished} finished task{'' if finished == 1 else 's'}.",
    )
    return run


def lacks_worker(run: RunRecord, now: datetime | None = None) -> bool:
    """Whether a run has waited so long that its worker probably never came or is gone."""
    now = now or datetime.now(UTC)
    if run.status == "queued":
        return run.created_at <= now - timedelta(seconds=QUEUE_PATIENCE_SECONDS)
    seen = run.worker_seen_at
    return (
        run.status in {"planning", "executing"}
        and seen is not None
        and seen <= now - timedelta(seconds=2 * STALE_SECONDS)
    )


def _reopen_unfinished_work(session: Session, run_id: UUID) -> None:
    """Work that was under way starts again; that is not a failure of its agent."""
    session.execute(
        update(TaskRecord)
        .where(TaskRecord.run_id == run_id, TaskRecord.status.in_(["assigned", "running"]))
        .values(status="pending")
    )
    session.execute(
        update(TaskAssignmentRecord)
        .where(TaskAssignmentRecord.run_id == run_id, TaskAssignmentRecord.status == "assigned")
        .values(status="cancelled", ended_at=datetime.now(UTC))
    )


def beat(session: Session, *, run_id: UUID, token: UUID) -> bool:
    """Show that the worker is alive; false once it no longer holds the run."""
    held = session.scalar(
        update(RunRecord)
        .where(
            RunRecord.id == run_id,
            RunRecord.worker_token == token,
            RunRecord.status.in_(["planning", "executing"]),
        )
        .values(worker_seen_at=datetime.now(UTC))
        .returning(RunRecord.id)
    )
    return held is not None


def release_run(session: Session, *, run_id: UUID, token: UUID) -> None:
    """Give the run up on purpose, so the next worker can continue it at once."""
    session.execute(
        update(RunRecord)
        .where(
            RunRecord.id == run_id,
            RunRecord.worker_token == token,
            RunRecord.status.in_(["planning", "executing"]),
        )
        .values(worker_seen_at=datetime.now(UTC), worker_token=None)
    )


def expire_worker_run(
    session: Session, *, owner_id: UUID, run_id: UUID, summary: str = _TIMED_OUT
) -> bool:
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
        summary=summary,
    )
    if event is None:
        raise RuntimeError("Run disappeared before its timeout event was recorded.")
    return True
