"""HTTP integration tests for the agent discovery endpoints."""

from typing import Any, Protocol
from uuid import uuid4

from aetherforge_api.models import AgentCardRecord
from aetherforge_api.registry import deactivate_agent, register_agent
from aetherforge_core.domain.agent_card import AgentCard
from sqlalchemy import update
from sqlalchemy.orm import Session


class JsonResponse(Protocol):
    """The part of an HTTP response asserted by these tests."""

    status_code: int

    def json(self) -> Any: ...


class AgentTestClient(Protocol):
    """The GET request interface needed by the agent route tests."""

    def get(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
    ) -> JsonResponse: ...


def make_agent_card(
    name: str | None = None,
    capabilities: tuple[str, ...] = ("python.repair",),
) -> AgentCard:
    """Build an agent card for a route test."""
    return AgentCard(
        id=uuid4(),
        name=name or f"Route Test Agent {uuid4().hex}",
        version="1.0.0",
        capabilities=capabilities,
        allowed_tools=("pytest",),
    )


def test_list_agents_returns_active_cards(
    api_client: AgentTestClient,
    db_session: Session,
) -> None:
    db_session.execute(update(AgentCardRecord).values(active=False))
    active_card = make_agent_card(name="Active Agent")
    inactive_card = make_agent_card(name="Inactive Agent")
    register_agent(db_session, active_card)
    register_agent(db_session, inactive_card)
    deactivate_agent(db_session, inactive_card.id)

    response = api_client.get("/api/v1/agents")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(active_card.id),
            "name": "Active Agent",
            "version": "1.0.0",
            "capabilities": ["python.repair"],
            "allowed_tools": ["pytest"],
            "description": "",
            "input_kinds": [],
            "output_kind": "finding",
            "authorization_scopes": [],
            "execution_mode": "rules",
        }
    ]


def test_list_agents_filters_by_capability(
    api_client: AgentTestClient,
    db_session: Session,
) -> None:
    db_session.execute(update(AgentCardRecord).values(active=False))
    repair_card = make_agent_card(name="Repair Agent")
    review_card = make_agent_card(
        name="Review Agent",
        capabilities=("python.review",),
    )
    register_agent(db_session, repair_card)
    register_agent(db_session, review_card)

    response = api_client.get("/api/v1/agents", params={"capability": "python.review"})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [str(review_card.id)]


def test_get_agent_returns_active_card(
    api_client: AgentTestClient,
    db_session: Session,
) -> None:
    agent_card = make_agent_card()
    register_agent(db_session, agent_card)

    response = api_client.get(f"/api/v1/agents/{agent_card.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(agent_card.id)


def test_get_agent_returns_structured_404_for_missing_or_inactive_card(
    api_client: AgentTestClient,
    db_session: Session,
) -> None:
    inactive_card = make_agent_card()
    register_agent(db_session, inactive_card)
    deactivate_agent(db_session, inactive_card.id)

    missing_response = api_client.get(f"/api/v1/agents/{uuid4()}")
    inactive_response = api_client.get(f"/api/v1/agents/{inactive_card.id}")

    assert missing_response.status_code == 404
    assert missing_response.json() == {"code": "not_found", "message": "Agent not found."}
    assert inactive_response.status_code == 404


def test_agent_routes_return_structured_422_for_invalid_inputs(
    api_client: AgentTestClient,
) -> None:
    invalid_id_response = api_client.get("/api/v1/agents/not-a-uuid")
    blank_capability_response = api_client.get(
        "/api/v1/agents",
        params={"capability": "   "},
    )

    assert invalid_id_response.status_code == 422
    assert invalid_id_response.json() == {
        "code": "validation_error",
        "message": "Request validation failed.",
    }
    assert blank_capability_response.status_code == 422
