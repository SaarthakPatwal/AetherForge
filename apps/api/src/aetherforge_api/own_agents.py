"""Agents that a person creates: a name, a job in plain words, and permitted tools.

They join question runs as extra specialists between searching and explaining. Their
instructions shape what they look for; they cannot change limits, approve anything, or
reach data that built-in agents cannot.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

from aetherforge_core.domain.agent_card import AgentCard, ExecutionMode
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aetherforge_api.models import AgentCardRecord
from aetherforge_api.registry import to_domain

QUESTION_SCOPE = "repository-question"
READ_TOOL = "repository.read"
MAX_OWN_AGENTS = 10
MAX_PER_RUN = 3


class NameTaken(ValueError):
    """The name belongs to a built-in agent or to another of the person's agents."""


class TooManyAgents(ValueError):
    """The person has reached the limit."""


@dataclass(frozen=True, slots=True)
class OwnAgent:
    card: AgentCard
    instructions: str


def list_own_agents(session: Session, owner_id: UUID) -> tuple[OwnAgent, ...]:
    rows = session.scalars(
        select(AgentCardRecord)
        .where(AgentCardRecord.owner_id == owner_id, AgentCardRecord.active.is_(True))
        .order_by(AgentCardRecord.name)
    )
    return tuple(OwnAgent(to_domain(row), row.instructions or "") for row in rows)


def save_own_agent(
    session: Session,
    *,
    owner_id: UUID,
    name: str,
    description: str,
    instructions: str,
    may_search: bool,
    replaces: UUID | None = None,
) -> OwnAgent | None:
    """Create an agent, or a new version of one; ``None`` if that one does not exist.

    Finished runs keep pointing at the version that worked on them, so a changed agent
    is a new record and starts without a track record.
    """
    current = {item.card.id: item.card for item in list_own_agents(session, owner_id)}
    if replaces is not None and replaces not in current:
        return None
    others = [card.name.lower() for key, card in current.items() if key != replaces]
    built_in = session.scalar(
        select(AgentCardRecord.id)
        .where(AgentCardRecord.owner_id.is_(None), func.lower(AgentCardRecord.name) == name.lower())
        .limit(1)
    )
    if built_in is not None or name.lower() in others:
        raise NameTaken("That name is already used by another agent.")
    if replaces is None and len(current) >= MAX_OWN_AGENTS:
        raise TooManyAgents(f"You can have {MAX_OWN_AGENTS} agents. Remove one first.")
    if replaces is not None:
        retire_own_agent(session, owner_id=owner_id, agent_id=replaces)
    earlier = session.scalar(
        select(func.count())
        .select_from(AgentCardRecord)
        .where(AgentCardRecord.owner_id == owner_id, AgentCardRecord.name == name)
    )
    agent_id = uuid4()
    record = AgentCardRecord(
        id=agent_id,
        owner_id=owner_id,
        instructions=instructions,
        name=name,
        version=f"{(earlier or 0) + 1}.0.0",
        # Its own skill, so it is chosen for its own task and for no other.
        capabilities=[f"own.{agent_id.hex[:12]}"],
        allowed_tools=[READ_TOOL] if may_search else [],
        input_schema={"kinds": ["objective", "evidence"]},
        output_schema={"kind": "finding"},
        authorization_scopes=[QUESTION_SCOPE],
        description=description,
        execution_mode=ExecutionMode.MODEL.value,
    )
    session.add(record)
    session.flush()
    return OwnAgent(to_domain(record), instructions)


def retire_own_agent(session: Session, *, owner_id: UUID, agent_id: UUID) -> bool:
    """Take an agent out of use. Its record stays, because finished runs refer to it."""
    record = session.get(AgentCardRecord, agent_id)
    if record is None or record.owner_id != owner_id or not record.active:
        return False
    record.active = False
    session.flush()
    return True


def chosen_agents(
    session: Session, *, owner_id: UUID, wanted: tuple[str, ...]
) -> tuple[OwnAgent, ...]:
    """The person's active agents that a run asked for."""
    return tuple(item for item in list_own_agents(session, owner_id) if str(item.card.id) in wanted)
