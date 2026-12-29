"""SQLAlchemy persistence model for a versioned agent registry entry."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class AgentCardRecord(Base):
    """A stored agent card used by the agent registry."""

    __tablename__ = "agent_cards"
    __table_args__ = (
        UniqueConstraint("id", "version", name="uq_agent_cards_id_version"),
        UniqueConstraint(
            "owner_id",
            "name",
            "version",
            name="uq_agent_cards_owner_name_version",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "(owner_id IS NULL) = (instructions IS NULL)",
            name="ck_agent_cards_owned_has_instructions",
        ),
        CheckConstraint(
            "execution_mode IN ('model', 'rules', 'tool')", name="ck_agent_cards_execution_mode"
        ),
        CheckConstraint("length(trim(name)) > 0", name="ck_agent_cards_name_nonblank"),
        CheckConstraint("length(trim(version)) > 0", name="ck_agent_cards_version_nonblank"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    # Set only for an agent that a person created; built-in agents belong to everyone.
    owner_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", name="fk_agent_cards_owner", ondelete="RESTRICT")
    )
    instructions: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    capabilities: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    input_schema: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    output_schema: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    allowed_tools: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    authorization_scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    availability: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    execution_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="rules", server_default="rules"
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
