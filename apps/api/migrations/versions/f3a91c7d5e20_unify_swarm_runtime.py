"""Store both workflows, agent findings, and audited calls in one run model."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f3a91c7d5e20"
down_revision: str | Sequence[str] | None = "c73c62db478a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EVIDENCE_KINDS = (
    "kind IN ('source_reference', 'repository_tree', 'test_result', "
    "'event', 'control', 'policy', 'vendor')"
)


def upgrade() -> None:
    """Add columns with safe defaults so existing repair runs stay readable."""
    op.add_column(
        "agent_cards", sa.Column("description", sa.Text(), nullable=False, server_default="")
    )
    op.add_column(
        "agent_cards",
        sa.Column("execution_mode", sa.String(16), nullable=False, server_default="rules"),
    )
    op.create_check_constraint(
        "ck_agent_cards_execution_mode",
        "agent_cards",
        "execution_mode IN ('model', 'rules', 'tool')",
    )

    op.add_column(
        "runs", sa.Column("workflow", sa.String(16), nullable=False, server_default="repair")
    )
    op.add_column("runs", sa.Column("parent_run_id", sa.Uuid(), nullable=True))
    op.add_column(
        "runs",
        sa.Column(
            "options", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
    )
    op.add_column("runs", sa.Column("report", postgresql.JSONB(), nullable=True))
    op.alter_column("runs", "repository_id", existing_type=sa.Uuid(), nullable=True)
    op.create_foreign_key(
        "fk_runs_parent_run", "runs", "runs", ["parent_run_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_check_constraint("ck_runs_workflow_valid", "runs", "workflow IN ('repair', 'risk')")
    op.create_check_constraint(
        "ck_runs_repository_matches_workflow",
        "runs",
        "(workflow = 'repair') = (repository_id IS NOT NULL)",
    )

    op.add_column(
        "task_assignments",
        sa.Column("selection_reason", sa.Text(), nullable=False, server_default=""),
    )

    op.drop_constraint("ck_repositories_source_github", "repositories", type_="check")
    op.create_check_constraint(
        "ck_repositories_source_github", "repositories", "source_type IN ('github', 'bundled')"
    )
    op.drop_constraint("ck_evidence_kind_valid", "evidence", type_="check")
    op.create_check_constraint("ck_evidence_kind_valid", "evidence", _EVIDENCE_KINDS)
    op.add_column("evidence", sa.Column("citation_id", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_evidence_run_citation", "evidence", ["run_id", "citation_id"])

    op.create_table(
        "findings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(200), nullable=False),
        sa.Column("agent_version", sa.String(64), nullable=False),
        sa.Column("execution_mode", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("citations", postgresql.JSONB(), nullable=False),
        sa.Column("confidence", sa.String(16), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_findings_task_run",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "confidence IN ('low', 'moderate', 'high')", name="ck_findings_confidence"
        ),
        sa.CheckConstraint("length(trim(summary)) > 0", name="ck_findings_summary_nonblank"),
    )
    op.create_index("ix_findings_run_created_at", "findings", ["run_id", "created_at"])

    op.create_table(
        "agent_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("succeeded", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("detail", sa.String(500), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "run_id"],
            ["tasks.id", "tasks.run_id"],
            name="fk_agent_calls_task_run",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("kind IN ('tool', 'model')", name="ck_agent_calls_kind"),
        sa.CheckConstraint(
            "duration_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0",
            name="ck_agent_calls_measures_nonnegative",
        ),
    )
    op.create_index("ix_agent_calls_run_created_at", "agent_calls", ["run_id", "created_at"])


def downgrade() -> None:
    """Refuse to discard risk runs or bundled repositories silently."""
    connection = op.get_bind()
    blocking = connection.scalar(
        sa.text(
            "SELECT (SELECT count(*) FROM runs WHERE workflow = 'risk')"
            " + (SELECT count(*) FROM repositories WHERE source_type = 'bundled')"
        )
    )
    if blocking:
        raise RuntimeError("Remove risk runs and bundled repositories before downgrading.")
    op.drop_table("agent_calls")
    op.drop_table("findings")
    op.drop_constraint("uq_evidence_run_citation", "evidence", type_="unique")
    op.drop_column("evidence", "citation_id")
    op.drop_constraint("ck_evidence_kind_valid", "evidence", type_="check")
    op.create_check_constraint(
        "ck_evidence_kind_valid", "evidence", "kind IN ('source_reference', 'repository_tree')"
    )
    op.drop_constraint("ck_repositories_source_github", "repositories", type_="check")
    op.create_check_constraint(
        "ck_repositories_source_github", "repositories", "source_type = 'github'"
    )
    op.drop_column("task_assignments", "selection_reason")
    op.drop_constraint("ck_runs_repository_matches_workflow", "runs", type_="check")
    op.drop_constraint("ck_runs_workflow_valid", "runs", type_="check")
    op.drop_constraint("fk_runs_parent_run", "runs", type_="foreignkey")
    op.alter_column("runs", "repository_id", existing_type=sa.Uuid(), nullable=False)
    for column in ("report", "options", "parent_run_id", "workflow"):
        op.drop_column("runs", column)
    op.drop_constraint("ck_agent_cards_execution_mode", "agent_cards", type_="check")
    op.drop_column("agent_cards", "execution_mode")
    op.drop_column("agent_cards", "description")
