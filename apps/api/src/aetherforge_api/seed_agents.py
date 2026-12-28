"""Publish the cards of all executable agents to the PostgreSQL registry."""

from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.catalog import published_cards
from aetherforge_api.database import SessionLocal
from aetherforge_api.models import AgentCardRecord
from aetherforge_api.registry import register_agent

# Version 1 cards described roles that no executable agent stood behind.
_RETIRED = tuple(
    uuid5(NAMESPACE_URL, f"aetherforge.demo-agent.python.{role}")
    for role in ("inspect", "repair", "review")
)


def seed_demo_agents(session: Session) -> int:
    """Publish missing cards and refresh descriptions; return how many were added."""
    added = 0
    for card in published_cards():
        existing = session.get(AgentCardRecord, card.id)
        if existing is None:
            register_agent(session, card)
            added += 1
            continue
        # Availability stays as an administrator left it.
        existing.capabilities = list(card.capabilities)
        existing.allowed_tools = list(card.allowed_tools)
        existing.authorization_scopes = list(card.authorization_scopes)
        existing.description = card.description
        existing.execution_mode = card.execution_mode.value
    for retired in session.scalars(select(AgentCardRecord).where(AgentCardRecord.id.in_(_RETIRED))):
        retired.active = False
    session.flush()
    return added


def main() -> int:
    """Synchronize the registry and report how many agent cards were added."""
    with SessionLocal.begin() as session:
        added = seed_demo_agents(session)
    print(f"Synchronized {len(published_cards())} executable agents; added {added} new cards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
