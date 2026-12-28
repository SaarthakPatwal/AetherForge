"""PostgreSQL tests for run recovery, cancellation, timeouts, and event history."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from aetherforge_api.cancellation import CancellationConflict, cancel_run
from aetherforge_api.event_history import read_event_page
from aetherforge_api.models import (
    RepositoryRecord,
    RunEventRecord,
    RunRecord,
    UserRecord,
)
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import append_run_event, claim_next_queued_run, create_run
from aetherforge_api.runtime_limits import expire_worker_run, recover_overdue_worker_run
from aetherforge_api.settings import AllowedGitHubRepository
from aetherforge_api.worker import RunWorker
from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker


def create_queued_run(session: Session) -> tuple[UUID, RunRecord]:
    """Create an isolated demo owner and queued repair run."""
    owner_subject = f"planner-test-{uuid4()}"
    seed_demo_repositories(
        session,
        owner_subject=owner_subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=f"{uuid4().int % 1_000_000_000:09d}",
                display_name="Planner integration repository",
            )
        ],
    )
    owner = session.scalar(select(UserRecord).where(UserRecord.provider_subject == owner_subject))
    assert owner is not None
    repository = session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.owner_id == owner.id)
    )
    assert repository is not None
    run = create_run(
        session,
        owner_id=owner.id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository.id,
            description="Repair a parser regression.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )
    return owner.id, run


def test_restart_recovery_expires_only_overdue_active_run(db_session: Session) -> None:
    owner_id, expired = create_queued_run(db_session)
    _, future = create_queued_run(db_session)
    assert claim_next_queued_run(db_session, owner_id=owner_id) is not None
    assert claim_next_queued_run(db_session, owner_id=future.owner_id) is not None
    assert expired.worker_deadline_at is not None
    assert future.worker_deadline_at is not None
    expired.worker_deadline_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.flush()

    assert recover_overdue_worker_run(db_session, now=datetime.now(UTC))
    assert expired.status == "failed"
    assert expired.ended_at is not None
    assert future.status == "planning"
    assert not recover_overdue_worker_run(db_session, now=datetime.now(UTC))
    events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == expired.id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert [event.event_type for event in events] == [
        "run.queued",
        "run.planning_started",
        "run.timed_out",
    ]


def test_worker_recovers_overdue_run_before_claiming_new_work(db_session: Session) -> None:
    owner_id, expired = create_queued_run(db_session)
    assert claim_next_queued_run(db_session, owner_id=owner_id) is not None
    expired.worker_deadline_at = datetime.now(UTC) - timedelta(seconds=1)
    _, queued = create_queued_run(db_session)
    db_session.flush()
    worker_sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(worker_sessions)
    assert worker.run_once()
    db_session.expire(expired)
    assert expired.status == "failed"
    assert queued.status == "queued"


def test_cancellation_is_idempotent_and_preserves_events(db_session: Session) -> None:

    owner_id, run = create_queued_run(db_session)
    assert cancel_run(db_session, owner_id=owner_id, run_id=run.id) is run
    assert run.status == "cancelled"
    assert run.ended_at is not None
    assert cancel_run(db_session, owner_id=owner_id, run_id=run.id) is run
    events = db_session.scalars(
        select(RunEventRecord).where(
            RunEventRecord.run_id == run.id, RunEventRecord.event_type == "run.cancelled"
        )
    ).all()
    assert len(events) == 1
    assert claim_next_queued_run(db_session, owner_id=owner_id) is None


def test_cancellation_hides_other_owner_and_rejects_terminal_run(db_session: Session) -> None:

    owner_id, run = create_queued_run(db_session)
    assert cancel_run(db_session, owner_id=uuid4(), run_id=run.id) is None
    run.status = "completed"
    db_session.flush()
    with pytest.raises(CancellationConflict):
        cancel_run(db_session, owner_id=owner_id, run_id=run.id)
    assert run.status == "completed"


def test_timeout_preserves_cancellation_and_is_idempotent(db_session: Session) -> None:

    owner_id, run = create_queued_run(db_session)
    cancel_run(db_session, owner_id=owner_id, run_id=run.id)
    assert expire_worker_run(db_session, owner_id=owner_id, run_id=run.id) is False
    assert run.status == "cancelled"
    other_owner, active_run = create_queued_run(db_session)
    active_run.status = "planning"
    db_session.flush()
    assert expire_worker_run(db_session, owner_id=uuid4(), run_id=active_run.id) is False
    assert expire_worker_run(db_session, owner_id=other_owner, run_id=active_run.id)
    assert expire_worker_run(db_session, owner_id=other_owner, run_id=active_run.id) is False
    events = db_session.scalars(
        select(RunEventRecord).where(
            RunEventRecord.run_id == active_run.id, RunEventRecord.event_type == "run.timed_out"
        )
    ).all()
    assert len(events) == 1


def test_event_pages_resume_without_duplicates(db_session: Session) -> None:

    owner_id, run = create_queued_run(db_session)
    for index in range(4):
        append_run_event(
            db_session,
            owner_id=owner_id,
            run_id=run.id,
            event_type="test.progress",
            summary=f"Step {index}",
        )
    first = read_event_page(db_session, owner_id=owner_id, run_id=run.id, limit=2)
    assert first is not None
    assert [event.sequence for event in first] == [1, 2]
    second = read_event_page(
        db_session, owner_id=owner_id, run_id=run.id, after_sequence=first[-1].sequence, limit=2
    )
    assert second is not None
    assert [event.sequence for event in second] == [3, 4]
    final = read_event_page(db_session, owner_id=owner_id, run_id=run.id, after_sequence=4)
    assert final is not None
    assert [event.sequence for event in final] == [5]
    assert read_event_page(db_session, owner_id=owner_id, run_id=run.id, after_sequence=5) == ()
    append_run_event(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        event_type="test.progress",
        summary="New progress",
    )
    fresh = read_event_page(db_session, owner_id=owner_id, run_id=run.id, after_sequence=5)
    assert fresh is not None
    assert [event.sequence for event in fresh] == [6]


def test_event_pages_reject_invalid_bounds_and_hide_other_owners(db_session: Session) -> None:

    owner_id, run = create_queued_run(db_session)
    assert read_event_page(db_session, owner_id=uuid4(), run_id=run.id) is None
    assert read_event_page(db_session, owner_id=owner_id, run_id=uuid4()) is None
    for cursor, limit in [(-1, 1), (0, 0), (0, 101)]:
        with pytest.raises(ValueError):
            read_event_page(
                db_session, owner_id=owner_id, run_id=run.id, after_sequence=cursor, limit=limit
            )


def test_event_cursor_http_validation(api_client: TestClient) -> None:
    for query in ["limit=0", "limit=101", "after_sequence=-1", "after_sequence=invalid"]:
        response = api_client.get(f"/api/v1/runs/{uuid4()}/events?{query}")
        assert response.status_code == 422
    response = api_client.get(f"/api/v1/runs/{uuid4()}/events?limit=1")
    assert response.status_code == 404
