"""Add advisory automated reviews for patch proposals."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e924f58a79ac"
down_revision: str | Sequence[str] | None = "c8e14b9a37fd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "automated_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "run_id", sa.Uuid(), sa.ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "proposal_id",
            sa.Uuid(),
            sa.ForeignKey("patch_proposals.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("reviewer_model", sa.String(100), nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("verdict IN ('pass', 'concern')", name="ck_automated_reviews_verdict"),
        sa.CheckConstraint(
            "length(trim(summary)) BETWEEN 1 AND 1000", name="ck_automated_reviews_summary"
        ),
        sa.CheckConstraint("length(trim(reviewer_model)) > 0", name="ck_automated_reviews_model"),
    )


def downgrade() -> None:
    op.drop_table("automated_reviews")
