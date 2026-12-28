"""SQLAlchemy model for typed results exchanged between agents."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class FindingRecord(Base):
    """One accepted agent finding, with a snapshot of who produced it and how."""

    __tablename__ = "findings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_findings_task_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint("confidence IN ('low', 'moderate', 'high')", name="ck_findings_confidence"),
        CheckConstraint("length(trim(summary)) > 0", name="ck_findings_summary_nonblank"),
        Index("ix_findings_run_created_at", "run_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(200), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    data: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
