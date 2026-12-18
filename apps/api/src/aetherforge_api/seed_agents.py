"""Seed the local demo agent cards used by the deterministic worker."""

from uuid import NAMESPACE_URL, uuid5

from aetherforge_core.domain.agent_card import AgentCard
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.database import SessionLocal
from aetherforge_api.models import AgentCardRecord
from aetherforge_api.registry import register_agent


def demo_agent_cards() -> tuple[AgentCard, ...]:
    """Return stable inspection, repair, and review agent identities."""
    definitions = (
        ("Python Inspection Agent", "python.inspect", "repository.read"),
        ("Python Repair Agent", "python.repair", "repository.patch"),
        ("Independent Review Agent", "python.review", "repository.diff"),
    )
    return tuple(
        AgentCard(
            id=uuid5(NAMESPACE_URL, f"aetherforge.demo-agent.{capability}"),
            name=name,
            version="1.0.0",
            capabilities=(capability,),
            allowed_tools=(tool,),
        )
        for name, capability, tool in definitions
    )


def seed_demo_agents(session: Session) -> int:
    """Ensure each local demo agent exists and is active for repeatable runs."""
    added = 0
    for card in demo_agent_cards():
        existing = session.scalar(
            select(AgentCardRecord).where(
                AgentCardRecord.name == card.name,
                AgentCardRecord.version == card.version,
            )
        )
        if existing is None:
            register_agent(session, card)
            added += 1
        else:
            existing.capabilities = list(card.capabilities)
            existing.allowed_tools = list(card.allowed_tools)
            existing.active = True
            existing.availability = "available"
    return added


def main() -> int:
    """Seed the local registry and report how many agent cards were added."""
    with SessionLocal.begin() as session:
        added = seed_demo_agents(session)
    print(f"Synchronized local demo agents; added {added} new agent cards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
