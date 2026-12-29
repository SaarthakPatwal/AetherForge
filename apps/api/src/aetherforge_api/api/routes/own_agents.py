"""Routes for the agents a person creates; everyone sees only their own."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from aetherforge_api.accounts import current_subject
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.own_agents import (
    READ_TOOL,
    NameTaken,
    OwnAgent,
    TooManyAgents,
    list_own_agents,
    retire_own_agent,
    save_own_agent,
)
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.agent_card import OwnAgentRequest, OwnAgentResponse
from aetherforge_api.schemas.errors import ErrorResponse

router = APIRouter(prefix="/own-agents", tags=["agents"])
type Database = Annotated[Session, Depends(get_db_session)]


def _owner(session: Session) -> UUID:
    owner_id = get_active_owner_id(session, current_subject())
    if owner_id is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return owner_id


def _response(agent: OwnAgent) -> OwnAgentResponse:
    card = agent.card
    return OwnAgentResponse(
        id=card.id,
        name=card.name,
        version=card.version,
        description=card.description,
        instructions=agent.instructions,
        may_search=READ_TOOL in card.allowed_tools,
    )


def _save(session: Session, request: OwnAgentRequest, replaces: UUID | None) -> OwnAgentResponse:
    try:
        agent = save_own_agent(
            session, owner_id=_owner(session), replaces=replaces, **request.model_dump()
        )
    except (NameTaken, TooManyAgents) as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found.")
    session.commit()
    return _response(agent)


@router.get("", response_model=list[OwnAgentResponse])
def read_own_agents(session: Database) -> list[OwnAgentResponse]:
    """List the agents this person created."""
    return [_response(agent) for agent in list_own_agents(session, _owner(session))]


@router.post(
    "",
    response_model=OwnAgentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def create_own_agent(request: OwnAgentRequest, session: Database) -> OwnAgentResponse:
    """Add an agent that can join question runs."""
    return _save(session, request, None)


@router.put(
    "/{agent_id}",
    response_model=OwnAgentResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def change_own_agent(
    agent_id: UUID, request: OwnAgentRequest, session: Database
) -> OwnAgentResponse:
    """Replace an agent with a new version, which gets a new ID."""
    return _save(session, request, agent_id)


@router.delete(
    "/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"model": ErrorResponse}},
)
def remove_own_agent(agent_id: UUID, session: Database) -> None:
    """Take an agent out of use; the runs it worked on keep their record."""
    if not retire_own_agent(session, owner_id=_owner(session), agent_id=agent_id):
        raise HTTPException(status_code=404, detail="Agent not found.")
    session.commit()
