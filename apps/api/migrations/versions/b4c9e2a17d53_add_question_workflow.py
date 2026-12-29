"""Allow runs that answer a question about a public repository.

Revision ID: b4c9e2a17d53
Revises: a7d2f4b81c36
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b4c9e2a17d53"
down_revision: str | Sequence[str] | None = "a7d2f4b81c36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _allow(values: str) -> None:
    op.drop_constraint("ck_runs_workflow_valid", "runs", type_="check")
    op.create_check_constraint("ck_runs_workflow_valid", "runs", f"workflow IN ({values})")


def upgrade() -> None:
    _allow("'repair', 'risk', 'question'")


def downgrade() -> None:
    """Fails while question runs exist, so their history is never discarded silently."""
    _allow("'repair', 'risk'")
