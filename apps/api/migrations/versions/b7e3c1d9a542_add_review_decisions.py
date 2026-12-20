"""add one-time human review decisions

Revision ID: b7e3c1d9a542
Revises: 91c2d4e8a610
Create Date: 2026-12-20 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e3c1d9a542"
down_revision: str | Sequence[str] | None = "91c2d4e8a610"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the immutable human review decision table."""
    op.create_table(
        "review_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decision IN ('approve', 'reject', 'investigate')",
            name="ck_review_decisions_decision_valid",
        ),
        sa.CheckConstraint(
            "length(trim(comment)) BETWEEN 1 AND 2000",
            name="ck_review_decisions_comment_length",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
            name="fk_review_decisions_reviewer_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.id"],
            name="fk_review_decisions_run_id_runs",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", name="uq_review_decisions_run_id"),
    )


def downgrade() -> None:
    """Drop review decision history."""
    op.drop_table("review_decisions")
