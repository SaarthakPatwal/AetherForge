"""Persistence model for a reviewable, unapplied unified diff."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class PatchProposalRecord(Base):
    """A bounded patch proposal pinned to one task and base revision."""

    __tablename__ = "patch_proposals"
    __table_args__ = (
        UniqueConstraint("id", "run_id", name="uq_patch_proposals_id_run"),
        ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_patch_proposals_task_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "length(trim(base_revision)) BETWEEN 40 AND 64",
            name="ck_patch_proposals_revision_length",
        ),
        CheckConstraint("length(trim(summary)) > 0", name="ck_patch_proposals_summary_nonblank"),
        CheckConstraint("length(diff) BETWEEN 1 AND 100000", name="ck_patch_proposals_diff_size"),
        CheckConstraint(
            "diff_hash ~ '^[0-9a-f]{64}$'",
            name="ck_patch_proposals_hash_sha256",
        ),
        CheckConstraint("status = 'proposed'", name="ck_patch_proposals_status_valid"),
        Index("ix_patch_proposals_run_created_at", "run_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    base_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    diff: Mapped[str] = mapped_column(Text, nullable=False)
    diff_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="proposed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
