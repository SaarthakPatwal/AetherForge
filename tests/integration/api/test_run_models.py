"""PostgreSQL integration tests for run and event persistence constraints."""

from uuid import UUID, uuid4

import pytest
from aetherforge_api.models import RepositoryRecord, RunEventRecord, RunRecord, UserRecord
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.settings import AllowedGitHubRepository
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def owned_repository(
    session: Session,
    *,
    owner_subject: str,
    provider_repo_id: str,
) -> tuple[UUID, UUID]:
    """Seed a repository and return its owner and repository UUIDs."""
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


def new_run(
    owner_id: UUID,
    repository_id: UUID,
    *,
    objective: str = "Repair the failing parser test.",
    status: str = "queued",
    duration: int = 300,
    retries: int = 2,
    tool_calls: int = 20,
) -> RunRecord:
    """Build a run record with optional values for constraint tests."""
    return RunRecord(
        owner_id=owner_id,
        repository_id=repository_id,
        objective_id=uuid4(),
        objective=objective,
        status=status,
        max_duration_seconds=duration,
        max_retries=retries,
        max_tool_calls=tool_calls,
    )


def test_run_stores_objective_limits_and_repository_owner(
    db_session: Session,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="run-owner",
        provider_repo_id="951234567",
    )
    run = new_run(owner_id, repository_id)
    db_session.add(run)
    db_session.flush()

    stored_run = db_session.get(RunRecord, run.id)

    assert stored_run is not None
    assert stored_run.owner_id == owner_id
    assert stored_run.repository_id == repository_id
    assert stored_run.objective == "Repair the failing parser test."
    assert stored_run.status == "queued"
    assert stored_run.max_duration_seconds == 300
    assert stored_run.max_retries == 2
    assert stored_run.max_tool_calls == 20


def test_run_database_constraint_requires_repository_to_belong_to_owner(
    db_session: Session,
) -> None:
    first_owner_id, _ = owned_repository(
        db_session,
        owner_subject="run-owner-one",
        provider_repo_id="961234567",
    )
    _, other_repository_id = owned_repository(
        db_session,
        owner_subject="run-owner-two",
        provider_repo_id="971234567",
    )
    db_session.add(new_run(first_owner_id, other_repository_id))

    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    ("duration", "retries", "tool_calls"),
    [(0, 0, 1), (300, -1, 1), (300, 1, 0)],
)
def test_run_database_constraints_validate_execution_limits(
    db_session: Session,
    duration: int,
    retries: int,
    tool_calls: int,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject=f"invalid-limits-{duration}-{retries}-{tool_calls}",
        provider_repo_id="981234567",
    )
    db_session.add(
        new_run(
            owner_id,
            repository_id,
            duration=duration,
            retries=retries,
            tool_calls=tool_calls,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    ("status", "objective"),
    [("unknown", "Repair parser"), ("queued", "   ")],
)
def test_run_database_constraints_validate_status_and_objective(
    db_session: Session,
    status: str,
    objective: str,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject=f"invalid-run-{status}-{len(objective)}",
        provider_repo_id="991234567",
    )
    db_session.add(new_run(owner_id, repository_id, status=status, objective=objective))

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_run_event_stores_timestamped_positive_sequence(
    db_session: Session,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="event-owner",
        provider_repo_id="992234567",
    )
    run = new_run(owner_id, repository_id)
    db_session.add(run)
    db_session.flush()
    event = RunEventRecord(
        run_id=run.id,
        sequence=1,
        event_type="run.queued",
        summary="Run accepted for processing.",
    )
    db_session.add(event)
    db_session.flush()

    stored_event = db_session.get(RunEventRecord, event.id)

    assert stored_event is not None
    assert stored_event.run_id == run.id
    assert stored_event.sequence == 1
    assert stored_event.event_type == "run.queued"
    assert stored_event.occurred_at is not None


def test_run_event_database_constraint_requires_unique_sequence_per_run(
    db_session: Session,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject="duplicate-event-owner",
        provider_repo_id="993234567",
    )
    run = new_run(owner_id, repository_id)
    db_session.add(run)
    db_session.flush()
    db_session.add_all(
        [
            RunEventRecord(
                run_id=run.id,
                sequence=1,
                event_type="run.queued",
                summary="Run queued.",
            ),
            RunEventRecord(
                run_id=run.id,
                sequence=1,
                event_type="run.started",
                summary="Run started.",
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    ("sequence", "event_type", "summary"),
    [(0, "run.started", "Started."), (1, "  ", "Started."), (1, "run.started", "  ")],
)
def test_run_event_database_constraints_validate_sequence_and_text(
    db_session: Session,
    sequence: int,
    event_type: str,
    summary: str,
) -> None:
    owner_id, repository_id = owned_repository(
        db_session,
        owner_subject=f"invalid-event-{sequence}-{len(event_type)}-{len(summary)}",
        provider_repo_id="994234567",
    )
    run = new_run(owner_id, repository_id)
    db_session.add(run)
    db_session.flush()
    db_session.add(
        RunEventRecord(
            run_id=run.id,
            sequence=sequence,
            event_type=event_type,
            summary=summary,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()
