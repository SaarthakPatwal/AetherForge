"""Persist a deadline for worker restart recovery."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d724f0b936ae"
down_revision: str | Sequence[str] | None = "e924f58a79ac"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("worker_deadline_at", sa.DateTime(timezone=True)))
    op.create_index("ix_runs_worker_deadline", "runs", ["worker_deadline_at"])


def downgrade() -> None:
    op.drop_index("ix_runs_worker_deadline", table_name="runs")
    op.drop_column("runs", "worker_deadline_at")
