"""Database operations for the versioned agent registry."""

from collections import Counter
from typing import cast
from uuid import UUID

from aetherforge_core.domain.agent_card import AgentCard, ExecutionMode
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    AgentCardRecord,
    ReviewDecisionRecord,
    RunRecord,
    TaskAssignmentRecord,
)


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
        input_schema={"kinds": list(agent_card.input_kinds)},
        output_schema={"kind": agent_card.output_kind},
        authorization_scopes=list(agent_card.authorization_scopes),
        description=agent_card.description,
        execution_mode=agent_card.execution_mode.value,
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


def available_agent_ids(session: Session, *, scope: str) -> frozenset[UUID]:
    """Return agents that are active, available, and authorized for a workflow."""
    return frozenset(
        session.scalars(
            select(AgentCardRecord.id).where(
                AgentCardRecord.active.is_(True),
                AgentCardRecord.availability == "available",
                AgentCardRecord.authorization_scopes.contains([scope]),
            )
        )
    )


def completion_rates(session: Session) -> dict[UUID, float]:
    """Estimate each agent's track record, smoothed toward one half.

    A finished or failed task counts once. When a person then approves or rejects
    the run, every agent whose work was in it is credited or blamed once more.
    Rehearsed failures are excluded so demonstrations do not harm a record.
    """
    real_run = ~RunRecord.options.has_key("simulate_failure")
    tasks = session.execute(
        select(TaskAssignmentRecord.agent_id, TaskAssignmentRecord.status, func.count())
        .join(RunRecord, TaskAssignmentRecord.run_id == RunRecord.id)
        .where(TaskAssignmentRecord.status.in_(["completed", "failed"]), real_run)
        .group_by(TaskAssignmentRecord.agent_id, TaskAssignmentRecord.status)
    )
    decisions = session.execute(
        select(TaskAssignmentRecord.agent_id, ReviewDecisionRecord.decision, func.count())
        .join(RunRecord, TaskAssignmentRecord.run_id == RunRecord.id)
        .join(ReviewDecisionRecord, ReviewDecisionRecord.run_id == RunRecord.id)
        .where(
            TaskAssignmentRecord.status == "completed",
            ReviewDecisionRecord.decision.in_(["approve", "reject"]),
            real_run,
        )
        .group_by(TaskAssignmentRecord.agent_id, ReviewDecisionRecord.decision)
    )
    good: Counter[UUID] = Counter()
    total: Counter[UUID] = Counter()
    for agent_id, outcome, count in (*tasks, *decisions):
        total[agent_id] += count
        if outcome in {"completed", "approve"}:
            good[agent_id] += count
    return {agent_id: (good[agent_id] + 1) / (count + 2) for agent_id, count in total.items()}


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
        description=record.description,
        input_kinds=tuple(cast(list[str], (record.input_schema or {}).get("kinds", []))),
        output_kind=str((record.output_schema or {}).get("kind", "finding")),
        authorization_scopes=tuple(record.authorization_scopes),
        execution_mode=ExecutionMode(record.execution_mode),
    )
