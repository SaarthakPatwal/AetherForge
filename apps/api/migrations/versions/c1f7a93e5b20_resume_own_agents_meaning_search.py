"""Resume interrupted runs, let people add agents, and cache code embeddings.

Revision ID: c1f7a93e5b20
Revises: b4c9e2a17d53
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c1f7a93e5b20"
down_revision: str | Sequence[str] | None = "b4c9e2a17d53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("worker_token", sa.Uuid()))
    op.add_column("runs", sa.Column("worker_seen_at", sa.DateTime(timezone=True)))
    op.add_column("runs", sa.Column("checkpoint", postgresql.JSONB(none_as_null=True)))
    op.add_column(
        "tasks", sa.Column("optional", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("agent_cards", sa.Column("owner_id", sa.Uuid()))
    op.add_column("agent_cards", sa.Column("instructions", sa.Text()))
    op.create_foreign_key(
        "fk_agent_cards_owner", "agent_cards", "users", ["owner_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_check_constraint(
        "ck_agent_cards_owned_has_instructions",
        "agent_cards",
        "(owner_id IS NULL) = (instructions IS NULL)",
    )
    op.drop_constraint("uq_agent_cards_name_version", "agent_cards", type_="unique")
    op.create_unique_constraint(
        "uq_agent_cards_owner_name_version",
        "agent_cards",
        ["owner_id", "name", "version"],
        postgresql_nulls_not_distinct=True,
    )
    op.create_table(
        "embeddings",
        sa.Column("model", sa.String(200), primary_key=True),
        sa.Column("content_hash", sa.String(64), primary_key=True),
        sa.Column("vector", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    """Fails while two owners share an agent name, so nobody's agent is dropped silently."""
    op.drop_table("embeddings")
    op.drop_constraint("uq_agent_cards_owner_name_version", "agent_cards", type_="unique")
    op.create_unique_constraint("uq_agent_cards_name_version", "agent_cards", ["name", "version"])
    op.drop_constraint("ck_agent_cards_owned_has_instructions", "agent_cards", type_="check")
    op.drop_constraint("fk_agent_cards_owner", "agent_cards", type_="foreignkey")
    op.drop_column("agent_cards", "instructions")
    op.drop_column("agent_cards", "owner_id")
    op.drop_column("tasks", "optional")
    op.drop_column("runs", "checkpoint")
    op.drop_column("runs", "worker_seen_at")
    op.drop_column("runs", "worker_token")
