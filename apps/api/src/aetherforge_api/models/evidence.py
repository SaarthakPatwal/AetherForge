"""SQLAlchemy persistence model for source and workflow evidence."""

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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class EvidenceRecord(Base):
    """A concise reference to evidence supporting one run task."""

    __tablename__ = "evidence"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_evidence_task_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "kind IN ('source_reference', 'repository_tree', 'test_result', "
            "'event', 'control', 'policy', 'vendor')",
            name="ck_evidence_kind_valid",
        ),
        CheckConstraint("length(trim(source_ref)) > 0", name="ck_evidence_source_nonblank"),
        CheckConstraint("length(trim(summary)) > 0", name="ck_evidence_summary_nonblank"),
        CheckConstraint(
            "content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'",
            name="ck_evidence_hash_sha256",
        ),
        UniqueConstraint("run_id", "citation_id", name="uq_evidence_run_citation"),
        Index("ix_evidence_run_created_at", "run_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    # The short identifier agents cite, unique within a run.
    citation_id: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    source_ref: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
