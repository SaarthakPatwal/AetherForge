"""add evidence records

Revision ID: 8d4b1a7f2c90
Revises: 5ce003801216
Create Date: 2026-12-19 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "8d4b1a7f2c90"
down_revision: str | Sequence[str] | None = "5ce003801216"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the evidence reference table."""
    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("source_ref", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'",
            name="ck_evidence_hash_sha256",
        ),
        sa.CheckConstraint(
            "kind IN ('source_reference', 'repository_tree')",
            name="ck_evidence_kind_valid",
        ),
        sa.CheckConstraint(
            "length(trim(source_ref)) > 0",
            name="ck_evidence_source_nonblank",
        ),
        sa.CheckConstraint(
            "length(trim(summary)) > 0",
            name="ck_evidence_summary_nonblank",
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_evidence_task_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_run_created_at", "evidence", ["run_id", "created_at"])


def downgrade() -> None:
    """Drop the evidence reference table."""
    op.drop_index("ix_evidence_run_created_at", table_name="evidence")
    op.drop_table("evidence")
