"""Owner-scoped test result retrieval."""

from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from aetherforge_api.models import RunRecord, TestExecutionRecord, UserRecord


def list_test_executions(
    session: Session, *, owner_id: UUID, run_id: UUID
) -> tuple[TestExecutionRecord, ...] | None:
    owned = session.scalar(
        select(RunRecord.id)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id, RunRecord.owner_id == owner_id, UserRecord.status == "active"
        )
    )
    if owned is None:
        return None
    rows = session.scalars(
        select(TestExecutionRecord)
        .where(TestExecutionRecord.run_id == run_id)
        .order_by(
            # Attempt by attempt; within one attempt the original runs first.
            TestExecutionRecord.created_at,
            case((TestExecutionRecord.phase == "baseline", 0), else_=1),
            TestExecutionRecord.id,
        )
    )
    return tuple(rows.all())
