"""Add test execution results."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e14b9a37fd"
down_revision: str | Sequence[str] | None = "b7e3c1d9a542"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "test_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("phase", sa.String(16), nullable=False),
        sa.Column("command_profile", sa.String(100), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("output", sa.Text(), nullable=False),
        sa.Column("image_digest", sa.String(100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("phase IN ('baseline', 'patched')", name="ck_test_executions_phase"),
        sa.CheckConstraint("duration_ms >= 0", name="ck_test_executions_duration"),
        sa.CheckConstraint("length(output) <= 8192", name="ck_test_executions_output_size"),
        sa.CheckConstraint("length(trim(command_profile)) > 0", name="ck_test_executions_profile"),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name="fk_test_executions_run_id_runs", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_test_executions_run_phase", "test_executions", ["run_id", "phase"])


def downgrade() -> None:
    op.drop_index("ix_test_executions_run_phase", table_name="test_executions")
    op.drop_table("test_executions")
