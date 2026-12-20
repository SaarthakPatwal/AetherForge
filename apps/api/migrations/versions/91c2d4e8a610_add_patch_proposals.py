"""add bounded patch proposals

Revision ID: 91c2d4e8a610
Revises: 8d4b1a7f2c90
Create Date: 2026-12-20 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "91c2d4e8a610"
down_revision: str | Sequence[str] | None = "8d4b1a7f2c90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the durable, unapplied patch proposal table."""
    op.create_table(
        "patch_proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("base_revision", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("diff", sa.Text(), nullable=False),
        sa.Column("diff_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(trim(base_revision)) BETWEEN 40 AND 64",
            name="ck_patch_proposals_revision_length",
        ),
        sa.CheckConstraint(
            "length(trim(summary)) > 0",
            name="ck_patch_proposals_summary_nonblank",
        ),
        sa.CheckConstraint(
            "length(diff) BETWEEN 1 AND 100000",
            name="ck_patch_proposals_diff_size",
        ),
        sa.CheckConstraint(
            "diff_hash ~ '^[0-9a-f]{64}$'",
            name="ck_patch_proposals_hash_sha256",
        ),
        sa.CheckConstraint("status = 'proposed'", name="ck_patch_proposals_status_valid"),
        sa.ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_patch_proposals_task_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_patch_proposals_run_created_at",
        "patch_proposals",
        ["run_id", "created_at"],
    )


def downgrade() -> None:
    """Drop the patch proposal table."""
    op.drop_index("ix_patch_proposals_run_created_at", table_name="patch_proposals")
    op.drop_table("patch_proposals")
