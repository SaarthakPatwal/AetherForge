"""Transaction-neutral persistence operations for repair runs and events."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_event import RunEvent
from aetherforge_core.domain.run_limits import RunLimits
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aetherforge_api.models import RepositoryRecord, RunEventRecord, RunRecord, UserRecord


def create_run(
    session: Session,
    *,
    owner_id: UUID,
    objective: Objective,
    limits: RunLimits,
    base_revision: str | None = None,
    options: dict[str, object] | None = None,
    parent_run_id: UUID | None = None,
) -> RunRecord:
    """Create a queued run and its initial event without committing the transaction.

    The owner and repository must both be active, and the repository must belong
    to the owner. The caller controls commit or rollback.
    """
    repository_id = session.scalar(
        select(RepositoryRecord.id)
        .join(UserRecord, RepositoryRecord.owner_id == UserRecord.id)
        .where(
            RepositoryRecord.id == objective.repository_id,
            RepositoryRecord.owner_id == owner_id,
            RepositoryRecord.status == "active",
            UserRecord.status == "active",
        )
    )
    if repository_id is None:
        raise ValueError("Active repository not found for owner.")

    run = RunRecord(
        owner_id=owner_id,
        repository_id=objective.repository_id,
        objective_id=objective.id,
        objective=objective.description,
        status="queued",
        max_duration_seconds=limits.max_duration_seconds,
        max_retries=limits.max_retries,
        max_tool_calls=limits.max_tool_calls,
        base_revision=base_revision,
        workflow="repair",
        options=options or {},
        parent_run_id=parent_run_id,
    )
    return _queue(session, run)


def create_risk_run(
    session: Session,
    *,
    owner_id: UUID,
    signal: str,
    limits: RunLimits,
    options: dict[str, object],
    parent_run_id: UUID | None = None,
) -> RunRecord:
    """Queue a fictional risk investigation; it uses bundled evidence, not a repository."""
    run = RunRecord(
        owner_id=owner_id,
        objective_id=uuid4(),
        objective=signal,
        status="queued",
        max_duration_seconds=limits.max_duration_seconds,
        max_retries=limits.max_retries,
        max_tool_calls=limits.max_tool_calls,
        workflow="risk",
        options=options,
        parent_run_id=parent_run_id,
    )
    return _queue(session, run)


def create_question_run(
    session: Session,
    *,
    owner_id: UUID,
    question: str,
    limits: RunLimits,
    options: dict[str, object],
    parent_run_id: UUID | None = None,
) -> RunRecord:
    """Queue a question about a public repository; the worker reads it from GitHub."""
    run = RunRecord(
        owner_id=owner_id,
        objective_id=uuid4(),
        objective=question,
        status="queued",
        max_duration_seconds=limits.max_duration_seconds,
        max_retries=limits.max_retries,
        max_tool_calls=limits.max_tool_calls,
        workflow="question",
        options=options,
        parent_run_id=parent_run_id,
    )
    return _queue(session, run)


def create_follow_up_run(session: Session, *, parent: RunRecord, reviewer_note: str) -> RunRecord:
    """Queue a new swarm for a run a person sent back for further investigation."""
    # A rehearsed failure belongs to the original demonstration only.
    options = {key: value for key, value in parent.options.items() if key != "simulate_failure"}
    options["reviewer_note"] = reviewer_note
    limits = RunLimits(parent.max_duration_seconds, parent.max_retries, parent.max_tool_calls)
    if parent.workflow == "risk":
        return create_risk_run(
            session,
            owner_id=parent.owner_id,
            signal=parent.objective,
            limits=limits,
            options=options,
            parent_run_id=parent.id,
        )
    if parent.workflow == "question":
        return create_question_run(
            session,
            owner_id=parent.owner_id,
            question=parent.objective,
            limits=limits,
            options=options,
            parent_run_id=parent.id,
        )
    if parent.repository_id is None:
        raise RuntimeError("A repair run must have a repository.")
    return create_run(
        session,
        owner_id=parent.owner_id,
        objective=Objective(uuid4(), parent.repository_id, parent.objective),
        limits=limits,
        options=options,
        parent_run_id=parent.id,
    )


def _queue(session: Session, run: RunRecord) -> RunRecord:
    session.add(run)
    session.flush()
    event = append_run_event(
        session,
        run_id=run.id,
        owner_id=run.owner_id,
        event_type="run.queued",
        summary="Run accepted and queued."
        if run.parent_run_id is None
        else "Follow-up run queued at the reviewer's request.",
    )
    if event is None:
        raise RuntimeError("Newly created run could not be found for event recording.")
    return run


def claim_next_queued_run(
    session: Session,
    *,
    owner_id: UUID | None = None,
) -> RunRecord | None:
    """Claim the oldest queued run for planning without committing the transaction.

    Row-level ``SKIP LOCKED`` lets concurrent workers claim different runs. The
    caller owns the transaction and must commit the state change and event.
    ``owner_id`` is an optional scope useful for controlled workers and tests.
    """
    statement = (
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(RunRecord.status == "queued", UserRecord.status == "active")
        .order_by(RunRecord.created_at, RunRecord.id)
        .limit(1)
        .with_for_update(skip_locked=True, of=RunRecord)
    )
    if owner_id is not None:
        statement = statement.where(RunRecord.owner_id == owner_id)

    run = session.scalar(statement)
    if run is None:
        return None

    run.status = "planning"
    run.worker_token = uuid4()
    now = datetime.now(UTC)
    run.worker_seen_at = now
    run.worker_deadline_at = now + timedelta(seconds=run.max_duration_seconds)
    session.flush()
    event = append_run_event(
        session,
        run_id=run.id,
        owner_id=run.owner_id,
        event_type="run.planning_started",
        summary="A worker claimed the queued run for planning.",
    )
    if event is None:
        raise RuntimeError("Claimed run disappeared before its event could be recorded.")
    return run


def count_recent_runs(session: Session, *, owner_id: UUID) -> int:
    """Count the runs an owner started in the last 24 hours.

    The owner's row stays locked until the caller commits, so runs submitted at the same
    moment are counted one after another.
    """
    session.execute(
        select(UserRecord.id).where(UserRecord.id == owner_id).with_for_update(key_share=True)
    )
    since = datetime.now(UTC) - timedelta(days=1)
    return (
        session.scalar(
            select(func.count())
            .select_from(RunRecord)
            .where(RunRecord.owner_id == owner_id, RunRecord.created_at >= since)
        )
        or 0
    )


def get_active_owner_id(session: Session, owner_subject: str) -> UUID | None:
    """Return the configured owner ID only when the user is active."""
    return session.scalar(
        select(UserRecord.id).where(
            UserRecord.provider_subject == owner_subject,
            UserRecord.status == "active",
        )
    )


def list_runs(
    session: Session,
    *,
    owner_id: UUID,
    limit: int,
    offset: int,
) -> tuple[RunRecord, ...]:
    """Return an owner's runs, newest first, using bounded caller pagination."""
    statement = (
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(RunRecord.owner_id == owner_id, UserRecord.status == "active")
        .order_by(RunRecord.created_at.desc(), RunRecord.id)
        .limit(limit)
        .offset(offset)
    )
    return tuple(session.scalars(statement).all())


def has_follow_up(session: Session, run_id: UUID) -> bool:
    """Report whether a reviewer already continued this run."""
    return (
        session.scalar(select(RunRecord.id).where(RunRecord.parent_run_id == run_id).limit(1))
        is not None
    )


def get_run(
    session: Session, *, owner_id: UUID, run_id: UUID, lock: bool = False
) -> RunRecord | None:
    """Return a run only when it belongs to the requested active owner."""
    statement = (
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            UserRecord.status == "active",
        )
    )
    if lock:
        statement = statement.with_for_update(of=RunRecord)
    return session.scalar(statement)


def append_run_event(
    session: Session,
    *,
    run_id: UUID,
    owner_id: UUID,
    event_type: str,
    summary: str,
) -> RunEventRecord | None:
    """Append the next ordered event for an owned run without committing.

    Locking the run row serializes sequence allocation among concurrent writers.
    The database's unique `(run_id, sequence)` constraint remains the final guard.
    """
    run = session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            UserRecord.status == "active",
        )
        .with_for_update(of=RunRecord)
    )
    if run is None:
        return None

    last_sequence = session.scalar(
        select(func.max(RunEventRecord.sequence)).where(RunEventRecord.run_id == run_id)
    )
    event = RunEvent(
        id=uuid4(),
        run_id=run_id,
        sequence=(last_sequence or 0) + 1,
        event_type=event_type,
        occurred_at=datetime.now(UTC),
        summary=summary,
    )
    record = RunEventRecord(
        id=event.id,
        run_id=event.run_id,
        sequence=event.sequence,
        event_type=event.event_type,
        summary=event.summary,
        occurred_at=event.occurred_at,
    )
    session.add(record)
    session.flush()
    return record


def list_run_events(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> tuple[RunEventRecord, ...] | None:
    """List events in sequence order, or return ``None`` for an unowned run."""
    owned_run_id = session.scalar(
        select(RunRecord.id)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            UserRecord.status == "active",
        )
    )
    if owned_run_id is None:
        return None

    statement = (
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run_id)
        .order_by(RunEventRecord.sequence)
    )
    return tuple(session.scalars(statement).all())
