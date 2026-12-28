"""SQLAlchemy model for audited tool and model calls."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class AgentCallRecord(Base):
    """One bounded call made by an agent; prompts and answers are not stored."""

    __tablename__ = "agent_calls"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_agent_calls_task_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint("kind IN ('tool', 'model')", name="ck_agent_calls_kind"),
        CheckConstraint(
            "duration_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0",
            name="ck_agent_calls_measures_nonnegative",
        ),
        Index("ix_agent_calls_run_created_at", "run_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    detail: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
