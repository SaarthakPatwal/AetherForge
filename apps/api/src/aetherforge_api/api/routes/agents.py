"""Read-only routes for discovering active agents."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from aetherforge_api.accounts import current_subject
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.registry import (
    get_active_agent,
    list_active_agents,
    list_active_agents_for_capability,
)
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.agent_card import AgentCardResponse
from aetherforge_api.schemas.errors import ErrorResponse

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("", response_model=list[AgentCardResponse])
def read_agents(
    session: Annotated[Session, Depends(get_db_session)],
    capability: Annotated[str | None, Query(min_length=1, pattern=r".*\S.*")] = None,
) -> list[AgentCardResponse]:
    """List active agents, optionally filtered by a declared capability."""
    owner_id = get_active_owner_id(session, current_subject())
    if capability is None:
        agent_cards = list_active_agents(session, owner_id=owner_id)
    else:
        agent_cards = list_active_agents_for_capability(session, capability, owner_id=owner_id)
    return [AgentCardResponse.model_validate(card) for card in agent_cards]


@router.get(
    "/{agent_id}",
    response_model=AgentCardResponse,
    responses={404: {"model": ErrorResponse}},
)
def read_agent(
    agent_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> AgentCardResponse:
    """Return one active agent card by UUID."""
    owner_id = get_active_owner_id(session, current_subject())
    agent_card = get_active_agent(session, agent_id, owner_id=owner_id)
    if agent_card is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    return AgentCardResponse.model_validate(agent_card)
