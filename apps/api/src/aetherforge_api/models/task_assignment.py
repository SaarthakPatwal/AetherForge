"""SQLAlchemy model pinning a task assignment to an agent-card version."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class TaskAssignmentRecord(Base):
    """A task-to-agent assignment with a durable version snapshot."""

    __tablename__ = "task_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_task_assignments_task_run",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["agent_id", "agent_version"],
            ["agent_cards.id", "agent_cards.version"],
            name="fk_task_assignments_agent_version",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('assigned', 'completed', 'failed', 'cancelled')",
            name="ck_task_assignments_status_valid",
        ),
        CheckConstraint(
            "length(trim(agent_version)) > 0",
            name="ck_task_assignments_version_nonblank",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="assigned")
    selection_reason: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
