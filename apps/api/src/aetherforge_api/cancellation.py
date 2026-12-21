"""Transactional owner cancellation for persisted runs."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunRecord, TaskAssignmentRecord, TaskRecord, UserRecord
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
    now = datetime.now(UTC)
    for task in session.scalars(
        select(TaskRecord).where(
            TaskRecord.run_id == run_id,
            TaskRecord.status.in_(["pending", "assigned", "running", "blocked"]),
        )
    ):
        task.status = "cancelled"
    for assignment in session.scalars(
        select(TaskAssignmentRecord).where(
            TaskAssignmentRecord.run_id == run_id,
            TaskAssignmentRecord.status == "assigned",
        )
    ):
        assignment.status = "cancelled"
        assignment.ended_at = now
    run.status = "cancelled"
    run.ended_at = now
    session.flush()
    append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type="run.cancelled",
        summary="The owner cancelled outstanding run work.",
    )
    return run
