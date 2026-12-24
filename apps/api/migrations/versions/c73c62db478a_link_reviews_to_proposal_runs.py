"""Require automated reviews to reference proposals from the same run."""

from collections.abc import Sequence

from alembic import op

revision: str = "c73c62db478a"
down_revision: str | Sequence[str] | None = "d724f0b936ae"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint("uq_patch_proposals_id_run", "patch_proposals", ["id", "run_id"])
    op.drop_constraint(
        "automated_reviews_proposal_id_fkey", "automated_reviews", type_="foreignkey"
    )
    op.create_foreign_key(
        "fk_automated_reviews_proposal_run",
        "automated_reviews",
        "patch_proposals",
        ["proposal_id", "run_id"],
        ["id", "run_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_automated_reviews_proposal_run", "automated_reviews", type_="foreignkey")
    op.create_foreign_key(
        "automated_reviews_proposal_id_fkey",
        "automated_reviews",
        "patch_proposals",
        ["proposal_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint("uq_patch_proposals_id_run", "patch_proposals", type_="unique")
