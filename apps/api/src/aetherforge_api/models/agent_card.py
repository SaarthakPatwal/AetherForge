"""SQLAlchemy persistence model for a versioned agent registry entry."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, UniqueConstraint, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from aetherforge_api.db.base import Base


class AgentCardRecord(Base):
    """A stored agent card used by the agent registry."""

    __tablename__ = "agent_cards"
    __table_args__ = (
        UniqueConstraint("id", "version", name="uq_agent_cards_id_version"),
        UniqueConstraint("name", "version", name="uq_agent_cards_name_version"),
        CheckConstraint("length(trim(name)) > 0", name="ck_agent_cards_name_nonblank"),
        CheckConstraint("length(trim(version)) > 0", name="ck_agent_cards_version_nonblank"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    capabilities: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    input_schema: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    output_schema: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    allowed_tools: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    authorization_scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    availability: Mapped[str] = mapped_column(String(32), nullable=False, default="available")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
