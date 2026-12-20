"""Persistence model for an auditable human decision on a repair run."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class ReviewDecisionRecord(Base):
    """One immutable human review decision for a run's patch proposal."""

    __tablename__ = "review_decisions"
    __table_args__ = (
        UniqueConstraint("run_id", name="uq_review_decisions_run_id"),
        CheckConstraint(
            "decision IN ('approve', 'reject', 'investigate')",
            name="ck_review_decisions_decision_valid",
        ),
        CheckConstraint(
            "length(trim(comment)) BETWEEN 1 AND 2000",
            name="ck_review_decisions_comment_length",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "runs.id",
            name="fk_review_decisions_run_id_runs",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    reviewer_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_review_decisions_reviewer_id_users",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
