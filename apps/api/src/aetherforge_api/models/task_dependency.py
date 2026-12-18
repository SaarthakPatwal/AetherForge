"""SQLAlchemy model for a dependency edge between tasks in one run."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, PrimaryKeyConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class TaskDependencyRecord(Base):
    """States that one task must wait for another task in the same run."""

    __tablename__ = "task_dependencies"
    __table_args__ = (
        PrimaryKeyConstraint("run_id", "task_id", "depends_on_task_id"),
        ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_task_dependencies_task_run",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["depends_on_task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_task_dependencies_parent_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint("task_id <> depends_on_task_id", name="ck_task_dependencies_not_self"),
    )

    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    depends_on_task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
