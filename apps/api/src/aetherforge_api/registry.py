"""Database operations for the versioned agent registry."""

from collections.abc import Sequence
from uuid import UUID

from aetherforge_core.domain.agent_card import AgentCard
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import AgentCardRecord


def register_agent(session: Session, agent_card: AgentCard) -> AgentCard:
    """Stage a new agent card in the current transaction.

    The caller owns transaction completion and should commit or roll back the
    session. Duplicate name/version pairs raise SQLAlchemy's integrity error.
    """
    record = AgentCardRecord(
        id=agent_card.id,
        name=agent_card.name,
        version=agent_card.version,
        capabilities=list(agent_card.capabilities),
        allowed_tools=list(agent_card.allowed_tools),
    )
    session.add(record)
    session.flush()
    return agent_card


def get_agent(session: Session, agent_id: UUID) -> AgentCard | None:
    """Return an agent card by its identifier, including inactive records."""
    record = session.get(AgentCardRecord, agent_id)
    if record is None:
        return None
    return _to_domain(record)


def get_active_agent(session: Session, agent_id: UUID) -> AgentCard | None:
    """Return an active agent card by identifier, or ``None`` if unavailable."""
    record = session.get(AgentCardRecord, agent_id)
    if record is None or not record.active:
        return None
    return _to_domain(record)


def list_active_agents(session: Session) -> tuple[AgentCard, ...]:
    """Return all active agent cards in stable name/version order."""
    statement = (
        select(AgentCardRecord)
        .where(AgentCardRecord.active.is_(True))
        .order_by(AgentCardRecord.name, AgentCardRecord.version)
    )
    records = session.scalars(statement).all()
    return tuple(_to_domain(record) for record in records)


def list_active_agents_for_capability(
    session: Session,
    capability: str,
) -> tuple[AgentCard, ...]:
    """Return active agents that declare the requested capability."""
    if not capability.strip():
        raise ValueError("Capability must not be blank.")

    statement = (
        select(AgentCardRecord)
        .where(
            AgentCardRecord.active.is_(True),
            AgentCardRecord.capabilities.contains([capability]),
        )
        .order_by(AgentCardRecord.name, AgentCardRecord.version)
    )
    records = session.scalars(statement).all()
    return tuple(_to_domain(record) for record in records)


def select_available_agent_for_capabilities(
    session: Session,
    required_capabilities: Sequence[str],
) -> AgentCard | None:
    """Choose the first active, available agent satisfying every capability."""
    if not required_capabilities or any(not item.strip() for item in required_capabilities):
        raise ValueError("At least one nonblank required capability is needed.")

    statement = (
        select(AgentCardRecord)
        .where(
            AgentCardRecord.active.is_(True),
            AgentCardRecord.availability == "available",
            AgentCardRecord.capabilities.contains(list(required_capabilities)),
        )
        .order_by(AgentCardRecord.name, AgentCardRecord.version, AgentCardRecord.id)
        .limit(1)
    )
    record = session.scalar(statement)
    return _to_domain(record) if record is not None else None


def deactivate_agent(session: Session, agent_id: UUID) -> bool:
    """Deactivate an active agent and report whether its state changed."""
    record = session.get(AgentCardRecord, agent_id)
    if record is None or not record.active:
        return False

    record.active = False
    session.flush()
    return True


def _to_domain(record: AgentCardRecord) -> AgentCard:
    """Convert a persisted record to the framework-independent domain card."""
    return AgentCard(
        id=record.id,
        name=record.name,
        version=record.version,
        capabilities=tuple(record.capabilities),
        allowed_tools=tuple(record.allowed_tools),
    )
