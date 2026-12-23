"""Stored result for one baseline or patched test run."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class TestExecutionRecord(Base):
    __tablename__ = "test_executions"
    __table_args__ = (
        CheckConstraint("phase IN ('baseline', 'patched')", name="ck_test_executions_phase"),
        CheckConstraint("duration_ms >= 0", name="ck_test_executions_duration"),
        CheckConstraint("length(output) <= 8192", name="ck_test_executions_output_size"),
        CheckConstraint("length(trim(command_profile)) > 0", name="ck_test_executions_profile"),
        Index("ix_test_executions_run_phase", "run_id", "phase"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    phase: Mapped[str] = mapped_column(String(16), nullable=False)
    command_profile: Mapped[str] = mapped_column(String(100), nullable=False)
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    output: Mapped[str] = mapped_column(Text, nullable=False)
    image_digest: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
