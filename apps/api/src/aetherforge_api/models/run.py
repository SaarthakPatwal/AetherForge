"""SQLAlchemy model for a persisted repair run."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class RunRecord(Base):
    """A repair objective and its bounded execution state."""

    __tablename__ = "runs"
    __table_args__ = (
        Index("ix_runs_worker_deadline", "worker_deadline_at"),
        UniqueConstraint("id", "objective_id", name="uq_runs_id_objective_id"),
        ForeignKeyConstraint(
            ["repository_id", "owner_id"],
            ["repositories.id", "repositories.owner_id"],
            name="fk_runs_repository_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("objective_id", name="uq_runs_objective_id"),
        CheckConstraint(
            "status IN ('queued', 'planning', 'executing', 'verifying', "
            "'awaiting_review', 'completed', 'failed', 'cancelled', 'needs_investigation')",
            name="ck_runs_status_valid",
        ),
        CheckConstraint(
            "workflow IN ('repair', 'risk', 'question')", name="ck_runs_workflow_valid"
        ),
        CheckConstraint(
            "(workflow = 'repair') = (repository_id IS NOT NULL)",
            name="ck_runs_repository_matches_workflow",
        ),
        CheckConstraint("length(trim(objective)) > 0", name="ck_runs_objective_nonblank"),
        CheckConstraint("max_duration_seconds > 0", name="ck_runs_duration_positive"),
        CheckConstraint("max_retries >= 0", name="ck_runs_retries_nonnegative"),
        CheckConstraint("max_tool_calls > 0", name="ck_runs_tool_calls_positive"),
        CheckConstraint(
            "base_revision IS NULL OR length(trim(base_revision)) > 0",
            name="ck_runs_base_revision_nonblank",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    workflow: Mapped[str] = mapped_column(
        String(16), nullable=False, default="repair", server_default="repair"
    )
    repository_id: Mapped[UUID | None] = mapped_column(Uuid)
    parent_run_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("runs.id", name="fk_runs_parent_run", ondelete="RESTRICT")
    )
    options: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    report: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    objective_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    max_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False)
    max_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False)
    base_revision: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Which worker holds the run, and when it last showed that it is alive.
    worker_token: Mapped[UUID | None] = mapped_column(Uuid)
    worker_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the engine must remember to continue, beyond the task and finding records.
    checkpoint: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
