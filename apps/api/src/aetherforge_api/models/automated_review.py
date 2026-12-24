"""Stored advisory review of a verified patch proposal."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class AutomatedReviewRecord(Base):
    __tablename__ = "automated_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["proposal_id", "run_id"],
            ["patch_proposals.id", "patch_proposals.run_id"],
            name="fk_automated_reviews_proposal_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint("verdict IN ('pass', 'concern')", name="ck_automated_reviews_verdict"),
        CheckConstraint(
            "length(trim(summary)) BETWEEN 1 AND 1000", name="ck_automated_reviews_summary"
        ),
        CheckConstraint("length(trim(reviewer_model)) > 0", name="ck_automated_reviews_model"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    proposal_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, unique=True)
    reviewer_model: Mapped[str] = mapped_column(String(100), nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
