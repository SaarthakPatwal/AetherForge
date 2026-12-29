"""SQLAlchemy model for delegated work within a repair run."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class TaskRecord(Base):
    """A bounded unit of work associated with one persisted objective."""

    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "objective_id"],
            ["runs.id", "runs.objective_id"],
            name="fk_tasks_run_objective",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "run_id", name="uq_tasks_id_run"),
        CheckConstraint("length(trim(title)) > 0", name="ck_tasks_title_nonblank"),
        CheckConstraint("length(trim(description)) > 0", name="ck_tasks_description_nonblank"),
        CheckConstraint(
            "jsonb_typeof(required_capabilities) = 'array' "
            "AND jsonb_array_length(required_capabilities) > 0",
            name="ck_tasks_capabilities_nonempty_array",
        ),
        CheckConstraint(
            "status IN ('pending', 'assigned', 'running', 'completed', "
            "'failed', 'blocked', 'cancelled')",
            name="ck_tasks_status_valid",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_tasks_attempt_count_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    objective_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_capabilities: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # The run continues without an optional task if nobody can finish it.
    optional: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
