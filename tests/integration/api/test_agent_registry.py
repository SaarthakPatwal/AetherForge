"""PostgreSQL-backed tests for agent registry operations."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from aetherforge_api.database import engine
from aetherforge_api.registry import (
    deactivate_agent,
    get_agent,
    list_active_agents_for_capability,
    register_agent,
)
from aetherforge_core.domain.agent_card import AgentCard
from sqlalchemy.orm import Session


@pytest.fixture
def db_session() -> Iterator[Session]:
    """Provide a session whose database changes roll back after each test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


def make_agent_card(
    name: str = "Python Repair Agent",
    capabilities: tuple[str, ...] = ("python.repair",),
) -> AgentCard:
    """Create a valid agent card with a unique identity."""
    return AgentCard(
        id=uuid4(),
        name=name,
        version="1.0.0",
        capabilities=capabilities,
        allowed_tools=("pytest",),
    )


def test_register_and_get_agent_round_trip(db_session: Session) -> None:
    agent_card = make_agent_card()

    registered_card = register_agent(db_session, agent_card)
    retrieved_card = get_agent(db_session, agent_card.id)

    assert registered_card == agent_card
    assert retrieved_card == agent_card


def test_list_active_agents_filters_by_capability_and_status(db_session: Session) -> None:
    first = make_agent_card(name="Alpha Agent")
    inactive = make_agent_card(name="Beta Agent")
    other_capability = make_agent_card(
        name="Review Agent",
        capabilities=("python.review",),
    )
    for card in (first, inactive, other_capability):
        register_agent(db_session, card)
    assert deactivate_agent(db_session, inactive.id)

    matching_cards = list_active_agents_for_capability(db_session, "python.repair")

    assert matching_cards == (first,)


def test_list_active_agents_rejects_blank_capability(db_session: Session) -> None:
    with pytest.raises(ValueError, match="Capability must not be blank"):
        list_active_agents_for_capability(db_session, "  ")


def test_deactivate_agent_keeps_record_retrievable(db_session: Session) -> None:
    agent_card = make_agent_card()
    register_agent(db_session, agent_card)

    assert deactivate_agent(db_session, agent_card.id)
    assert not deactivate_agent(db_session, agent_card.id)
    assert get_agent(db_session, agent_card.id) == agent_card
    assert list_active_agents_for_capability(db_session, "python.repair") == ()


def test_get_and_deactivate_return_missing_for_unknown_agent(db_session: Session) -> None:
    missing_agent_id = uuid4()

    assert get_agent(db_session, missing_agent_id) is None
    assert not deactivate_agent(db_session, missing_agent_id)
