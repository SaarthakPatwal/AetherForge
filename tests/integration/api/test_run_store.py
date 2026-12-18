"""PostgreSQL integration tests for transaction-neutral run operations."""

from uuid import UUID, uuid4

import pytest
from aetherforge_api.models import RepositoryRecord, UserRecord
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import (
    append_run_event,
    claim_next_queued_run,
    create_run,
    get_run,
    list_run_events,
)
from aetherforge_api.settings import AllowedGitHubRepository
from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from sqlalchemy import select
from sqlalchemy.orm import Session


def owned_repository(
    session: Session,
    *,
    owner_subject: str,
    provider_repo_id: str,
) -> tuple[UUID, UUID]:
    """Seed one trusted repository and return its owner and repository IDs."""
    seed_demo_repositories(
        session,
        owner_subject=owner_subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=provider_repo_id,
                display_name=f"Demo {provider_repo_id}",
            )
        ],
    )
    owner = session.scalar(select(UserRecord).where(UserRecord.provider_subject == owner_subject))
    repository = session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.provider_repo_id == provider_repo_id)
    )
    assert owner is not None
    assert repository is not None
    return owner.id, repository.id


def test_create_run_persists_state_and_initial_event(db_session: Session) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="store-owner",
        provider_repo_id="901112345",
    )
    objective = Objective(
        id=uuid4(),
        repository_id=repository_id,
        description="Repair the parser regression.",
    )
    limits = RunLimits(max_duration_seconds=600, max_retries=2, max_tool_calls=30)

    run = create_run(
        db_session,
        owner_id=owner_id,
        objective=objective,
        limits=limits,
        base_revision="abc123",
    )
    events = list_run_events(db_session, owner_id=owner_id, run_id=run.id)

    assert run.id != objective.id
    assert run.objective_id == objective.id
    assert run.repository_id == repository_id
    assert run.status == "queued"
    assert run.max_duration_seconds == 600
    assert run.max_retries == 2
    assert run.max_tool_calls == 30
    assert run.base_revision == "abc123"
    assert events is not None
    assert len(events) == 1
    assert events[0].sequence == 1
    assert events[0].event_type == "run.queued"
    assert events[0].summary == "Run accepted and queued."
    assert db_session.in_transaction()


def test_get_run_is_scoped_to_its_owner(db_session: Session) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="run-owner",
        provider_repo_id="902112345",
    )
    other_owner_id, _ = owned_repository(
        db_session,
        owner_subject="different-run-owner",
        provider_repo_id="903112345",
    )
    run = create_run(
        db_session,
        owner_id=owner_id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository_id,
            description="Inspect a failing test.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )

    assert get_run(db_session, owner_id=owner_id, run_id=run.id) is run
    assert get_run(db_session, owner_id=other_owner_id, run_id=run.id) is None


def test_create_run_rejects_inactive_or_unowned_repository(db_session: Session) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="active-run-owner",
        provider_repo_id="904112345",
    )
    other_owner_id, _ = owned_repository(
        db_session,
        owner_subject="other-run-owner",
        provider_repo_id="905112345",
    )
    repository = db_session.get(RepositoryRecord, repository_id)
    assert repository is not None
    repository.status = "inactive"
    objective = Objective(
        id=uuid4(),
        repository_id=repository_id,
        description="Inspect repository state.",
    )
    limits = RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10)

    with pytest.raises(ValueError, match="Active repository not found for owner"):
        create_run(db_session, owner_id=owner_id, objective=objective, limits=limits)

    with pytest.raises(ValueError, match="Active repository not found for owner"):
        create_run(db_session, owner_id=other_owner_id, objective=objective, limits=limits)


def test_appended_events_receive_ordered_sequences(db_session: Session) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="event-writer",
        provider_repo_id="906112345",
    )
    run = create_run(
        db_session,
        owner_id=owner_id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository_id,
            description="Check parser behavior.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )

    second = append_run_event(
        db_session,
        run_id=run.id,
        owner_id=owner_id,
        event_type="task.created",
        summary="A bounded analysis task was created.",
    )
    third = append_run_event(
        db_session,
        run_id=run.id,
        owner_id=owner_id,
        event_type="task.started",
        summary="The analysis task started.",
    )
    events = list_run_events(db_session, owner_id=owner_id, run_id=run.id)

    assert second is not None
    assert third is not None
    assert (second.sequence, third.sequence) == (2, 3)
    assert events is not None
    assert [event.sequence for event in events] == [1, 2, 3]
    assert all(event.occurred_at.tzinfo is not None for event in events)


def test_run_event_operations_do_not_disclose_other_owners_runs(
    db_session: Session,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="event-owner",
        provider_repo_id="907112345",
    )
    other_owner_id, _ = owned_repository(
        db_session,
        owner_subject="event-reader",
        provider_repo_id="908112345",
    )
    run = create_run(
        db_session,
        owner_id=owner_id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository_id,
            description="Check ownership.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )

    assert (
        append_run_event(
            db_session,
            run_id=run.id,
            owner_id=other_owner_id,
            event_type="run.read",
            summary="Should not be stored.",
        )
        is None
    )
    assert list_run_events(db_session, owner_id=other_owner_id, run_id=run.id) is None
    assert get_run(db_session, owner_id=other_owner_id, run_id=run.id) is None


def test_run_event_operations_return_missing_for_unknown_run(db_session: Session) -> None:
    owner_id, _ = owned_repository(
        db_session,
        owner_subject="missing-run-owner",
        provider_repo_id="909112345",
    )

    assert (
        append_run_event(
            db_session,
            run_id=uuid4(),
            owner_id=owner_id,
            event_type="run.read",
            summary="No run exists.",
        )
        is None
    )
    assert list_run_events(db_session, owner_id=owner_id, run_id=uuid4()) is None


def test_worker_claims_queued_run_for_planning_and_records_event(
    db_session: Session,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="worker-claim-owner",
        provider_repo_id="910112345",
    )
    run = create_run(
        db_session,
        owner_id=owner_id,
        objective=Objective(
            id=uuid4(),
            repository_id=repository_id,
            description="Plan a bounded repair workflow.",
        ),
        limits=RunLimits(max_duration_seconds=300, max_retries=1, max_tool_calls=10),
    )

    claimed = claim_next_queued_run(db_session, owner_id=owner_id)

    assert claimed is not None
    assert claimed is run
    assert claimed.status == "planning"
    events = list_run_events(db_session, owner_id=owner_id, run_id=run.id)
    assert events is not None
    assert [event.event_type for event in events] == [
        "run.queued",
        "run.planning_started",
    ]
    assert claim_next_queued_run(db_session, owner_id=owner_id) is None
    assert db_session.in_transaction()
