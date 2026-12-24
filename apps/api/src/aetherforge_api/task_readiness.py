"""Dependency checks shared by the bounded task execution paths."""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from aetherforge_api.models import TaskDependencyRecord, TaskRecord


def prerequisites_complete(session: Session, *, run_id: UUID, task_id: UUID) -> bool:
    """Return true only when every prerequisite task in this run completed."""
    unfinished = session.scalar(
        select(TaskDependencyRecord.depends_on_task_id)
        .join(
            TaskRecord,
            and_(
                TaskRecord.id == TaskDependencyRecord.depends_on_task_id,
                TaskRecord.run_id == TaskDependencyRecord.run_id,
            ),
        )
        .where(
            TaskDependencyRecord.run_id == run_id,
            TaskDependencyRecord.task_id == task_id,
            TaskRecord.status != "completed",
        )
        .limit(1)
    )
    return unfinished is None
