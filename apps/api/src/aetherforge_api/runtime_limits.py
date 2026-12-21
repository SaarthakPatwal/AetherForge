"""Durable timeout transitions for the local worker."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunRecord, TaskAssignmentRecord, TaskRecord, UserRecord
from aetherforge_api.run_store import append_run_event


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
    run.status = "failed"
    run.ended_at = now
    session.flush()
    event = append_run_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="run.timed_out",
        summary="The worker exceeded the run duration limit.",
    )
    if event is None:
        raise RuntimeError("Run disappeared before its timeout event was recorded.")
    return True
