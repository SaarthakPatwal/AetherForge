"""PostgreSQL integration tests for run planning and agent selection."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from aetherforge_api.inspection_store import start_repository_inspection
from aetherforge_api.models import (
    AgentCardRecord,
    EvidenceRecord,
    RepositoryRecord,
    RunEventRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskDependencyRecord,
    TaskRecord,
    UserRecord,
)
from aetherforge_api.planning import persist_run_plan
from aetherforge_api.repository_inspection import (
    RepositoryFile,
    RepositorySnapshot,
)
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import claim_next_queued_run, create_run
from aetherforge_api.runtime_limits import recover_overdue_worker_run
from aetherforge_api.seed_agents import seed_demo_agents
from aetherforge_api.settings import AllowedGitHubRepository, settings
from aetherforge_api.task_readiness import prerequisites_complete
from aetherforge_api.worker import RunWorker
from aetherforge_core.domain.fake_planner_model import DeterministicFakePlannerModel
from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_dependency import TaskDependency
from aetherforge_core.domain.task_plan import TaskPlan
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


class FakeRepositoryReader:
    """Return a tiny source snapshot without network access or code execution."""

    def inspect(self, *, provider_repo_id: str, ref: str, objective: str) -> RepositorySnapshot:
        del objective
        assert provider_repo_id.isdecimal()
        return RepositorySnapshot(
            repository_name="demo/parser",
            revision="a" * 40,
            ref=ref,
            tree_entry_count=1,
            files=(
                RepositoryFile(
                    path="src/parser.py",
                    blob_sha="b" * 40,
                    content_hash="c" * 64,
                    content="def parser_value(raw: str) -> str:\n    return raw.strip()\n",
                ),
            ),
        )


class FailingRepositoryReader:
    """Fail safely to test the inspection recovery state."""

    def inspect(self, *, provider_repo_id: str, ref: str, objective: str) -> RepositorySnapshot:
        del provider_repo_id, ref, objective
        raise RuntimeError("Untrusted provider response detail.")


def test_inspection_waits_for_planned_prerequisite(db_session: Session) -> None:
    owner_id, run = create_queued_run(db_session)
    seed_demo_agents(db_session)
    assert claim_next_queued_run(db_session, owner_id=owner_id) is not None
    preflight = Task(
        id=uuid4(),
        objective_id=run.objective_id,
        title="Preflight review",
        description="Check the task before repository inspection.",
        required_capabilities=("python.review",),
    )
    inspection = Task(
        id=uuid4(),
        objective_id=run.objective_id,
        title="Inspect repository",
        description="Read the authorized source.",
        required_capabilities=("python.inspect",),
    )
    plan = TaskPlan(
        objective_id=run.objective_id,
        tasks=(preflight, inspection),
        dependencies=(TaskDependency(inspection.id, preflight.id),),
    )
    assert (
        persist_run_plan(db_session, owner_id=owner_id, run_id=run.id, plan=plan).status
        == "executing"
    )
    assert not prerequisites_complete(db_session, run_id=run.id, task_id=inspection.id)
    assert start_repository_inspection(db_session, owner_id=owner_id, run_id=run.id) is None
    preflight_record = db_session.get(TaskRecord, preflight.id)
    assert preflight_record is not None
    preflight_record.status = "completed"
    db_session.flush()
    assert prerequisites_complete(db_session, run_id=run.id, task_id=inspection.id)
    assert start_repository_inspection(db_session, owner_id=owner_id, run_id=run.id) is not None


def test_planning_persists_tasks_dependencies_and_capability_assignments(
    db_session: Session,
) -> None:
    owner_id, run = create_queued_run(db_session)
    seed_demo_agents(db_session)
    assert seed_demo_agents(db_session) == 0
    worker_sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    assert run.owner_id == owner_id
    worker = RunWorker(
        worker_sessions,
        DeterministicFakePlannerModel(),
        owner_id=owner_id,
        repository_reader=FakeRepositoryReader(),
    )

    assert worker.run_once()
    db_session.expire(run)
    assert run.status == "executing"
    tasks = db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run.id)).all()
    dependencies = db_session.scalars(
        select(TaskDependencyRecord).where(TaskDependencyRecord.run_id == run.id)
    ).all()
    assignments = db_session.scalars(
        select(TaskAssignmentRecord).where(TaskAssignmentRecord.run_id == run.id)
    ).all()
    assert len(tasks) == 3
    assert len(dependencies) == 2
    assert len(assignments) == 3
    assert {assignment.agent_version for assignment in assignments} == {"1.0.0"}
    assert {task.status for task in tasks} == {"assigned", "completed"}

    events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert events[0].event_type == "run.queued"
    assert events[1].event_type == "run.planning_started"
    assert events[-3].event_type == "task.started"
    assert events[-2].event_type == "repository.inspection_completed"
    assert events[-1].event_type == "task.completed"
    assert worker.run_once() is False
    assert db_session.in_transaction()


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
    worker = RunWorker(worker_sessions, DeterministicFakePlannerModel())
    assert worker.run_once()
    db_session.expire(expired)
    assert expired.status == "failed"
    assert queued.status == "queued"


def test_recovery_cancels_unfinished_tasks_and_assignments(db_session: Session) -> None:
    owner_id, run = create_queued_run(db_session)
    seed_demo_agents(db_session)
    assert claim_next_queued_run(db_session, owner_id=owner_id) is not None
    plan = DeterministicFakePlannerModel().create_plan(
        objective_id=run.objective_id, objective=run.objective
    )
    result = persist_run_plan(db_session, owner_id=owner_id, run_id=run.id, plan=plan)
    assert result.status == "executing"
    run.worker_deadline_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.flush()

    assert recover_overdue_worker_run(db_session, owner_id=owner_id)
    assert run.status == "failed"
    assert not recover_overdue_worker_run(db_session, owner_id=owner_id)
    tasks = db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run.id)).all()
    assignments = db_session.scalars(
        select(TaskAssignmentRecord).where(TaskAssignmentRecord.run_id == run.id)
    ).all()
    assert tasks and all(task.status == "cancelled" for task in tasks)
    assert assignments and all(assignment.status == "cancelled" for assignment in assignments)


def test_planning_without_a_required_agent_enters_investigation_state(
    db_session: Session,
) -> None:
    owner_id, run = create_queued_run(db_session)
    for agent in db_session.scalars(select(AgentCardRecord)).all():
        agent.active = False
    db_session.flush()
    claimed = claim_next_queued_run(db_session, owner_id=owner_id)
    assert claimed is not None
    plan = DeterministicFakePlannerModel().create_plan(
        objective_id=run.objective_id,
        objective=run.objective,
    )

    result = persist_run_plan(
        db_session,
        owner_id=owner_id,
        run_id=run.id,
        plan=plan,
    )

    assert result.status == "needs_investigation"
    assert db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run.id)).all() == []
    last_event = db_session.scalar(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence.desc())
    )
    assert last_event is not None
    assert last_event.event_type == "run.needs_investigation"


def test_api_submitted_objective_completes_local_planning_checkpoint(
    api_client: TestClient,
    db_session: Session,
) -> None:
    seed_demo_repositories(
        db_session,
        owner_subject=settings.demo_owner_subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=f"{uuid4().int % 1_000_000_000:09d}",
                display_name="HTTP planning checkpoint repository",
            )
        ],
    )
    owner = db_session.scalar(
        select(UserRecord).where(UserRecord.provider_subject == settings.demo_owner_subject)
    )
    assert owner is not None
    repository = db_session.scalar(
        select(RepositoryRecord).where(RepositoryRecord.owner_id == owner.id)
    )
    assert repository is not None
    seed_demo_agents(db_session)

    response = api_client.post(
        "/api/v1/runs",
        json={
            "repository_id": str(repository.id),
            "objective": "Repair a parser regression.",
            "limits": {
                "max_duration_seconds": 300,
                "max_retries": 1,
                "max_tool_calls": 10,
            },
        },
    )

    assert response.status_code == 201
    run_id = UUID(response.json()["id"])
    first_events = api_client.get(f"/api/v1/runs/{run_id}/events?limit=1")
    assert first_events.status_code == 200
    assert [event["sequence"] for event in first_events.json()] == [1]
    resumed_events = api_client.get(f"/api/v1/runs/{run_id}/events?after_sequence=1")
    assert resumed_events.status_code == 200
    assert resumed_events.json() == []
    worker_sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(
        worker_sessions,
        DeterministicFakePlannerModel(),
        owner_id=owner.id,
        repository_reader=FakeRepositoryReader(),
    )
    assert worker.run_once()

    run = db_session.get(RunRecord, run_id)
    assert run is not None
    db_session.expire(run)
    assert run.status == "executing"
    assert len(db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run_id)).all()) == 3
    evidence_records = db_session.scalars(
        select(EvidenceRecord).where(EvidenceRecord.run_id == run_id)
    ).all()
    assert len(evidence_records) == 1
    assert evidence_records[0].source_ref.startswith("src/parser.py#L")
    assert "return raw.strip()" not in evidence_records[0].summary
    evidence_response = api_client.get(f"/api/v1/runs/{run_id}/evidence")
    assert evidence_response.status_code == 200
    evidence_payload = evidence_response.json()
    assert len(evidence_payload) == 1
    assert evidence_payload[0]["source_ref"].startswith("src/parser.py#L")
    assert "content" not in evidence_payload[0]
    missing_evidence_response = api_client.get(f"/api/v1/runs/{uuid4()}/evidence")
    assert missing_evidence_response.status_code == 404

    repair_task = db_session.scalar(
        select(TaskRecord).where(
            TaskRecord.run_id == run_id,
            TaskRecord.required_capabilities.contains(["python.repair"]),
        )
    )
    assert repair_task is not None
    preflight = TaskRecord(
        run_id=run_id,
        objective_id=run.objective_id,
        title="Preflight check",
        description="Complete before submitting the repair.",
        required_capabilities=["python.review"],
        status="assigned",
    )
    db_session.add(preflight)
    db_session.flush()
    db_session.add(
        TaskDependencyRecord(
            run_id=run_id,
            task_id=repair_task.id,
            depends_on_task_id=preflight.id,
        )
    )
    db_session.flush()
    db_session.commit()
    patch_diff = """diff --git a/src/parser.py b/src/parser.py
index 1111111..2222222 100644
--- a/src/parser.py
+++ b/src/parser.py
@@ -1 +1 @@
-def parser_value(raw: str) -> str:
+def parser_value(raw: str) -> str:
    return raw.strip()
"""
    proposal_payload = {
        "task_id": str(repair_task.id),
        "base_revision": "a" * 40,
        "summary": "Make the parser signature explicit.",
        "diff": patch_diff,
    }
    blocked_proposal = api_client.post(
        f"/api/v1/runs/{run_id}/patch-proposals", json=proposal_payload
    )
    assert blocked_proposal.status_code == 409
    preflight.status = "completed"
    db_session.flush()
    proposal_response = api_client.post(
        f"/api/v1/runs/{run_id}/patch-proposals", json=proposal_payload
    )
    assert proposal_response.status_code == 201
    proposal = proposal_response.json()
    assert proposal["status"] == "proposed"
    assert proposal["base_revision"] == "a" * 40
    assert len(proposal["diff_hash"]) == 64
    listed_proposals = api_client.get(f"/api/v1/runs/{run_id}/patch-proposals")
    assert listed_proposals.status_code == 200
    assert [item["id"] for item in listed_proposals.json()] == [proposal["id"]]
    db_session.expire(repair_task)
    assert repair_task.status == "completed"
    other_owner_id, other_owner_run = create_queued_run(db_session)
    assert other_owner_id != owner.id
    hidden_proposals = api_client.get(f"/api/v1/runs/{other_owner_run.id}/patch-proposals")
    assert hidden_proposals.status_code == 404
    hidden_review = api_client.get(f"/api/v1/runs/{other_owner_run.id}/review")
    assert hidden_review.status_code == 404

    stale_proposal_response = api_client.post(
        f"/api/v1/runs/{run_id}/patch-proposals",
        json={
            "task_id": str(repair_task.id),
            "base_revision": "d" * 40,
            "summary": "A stale proposal.",
            "diff": patch_diff,
        },
    )
    assert stale_proposal_response.status_code == 409
    events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run_id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert events[-3].event_type == "patch.proposed"
    assert events[-2].event_type == "task.completed"
    assert events[-1].event_type == "run.awaiting_review"
    run = db_session.get(RunRecord, run_id)
    assert run is not None
    db_session.expire(run)
    assert run.status == "awaiting_review"

    review_response = api_client.post(
        f"/api/v1/runs/{run_id}/review",
        json={"decision": "approve", "comment": "The proposed change is acceptable."},
    )
    assert review_response.status_code == 201
    review_record = review_response.json()
    assert review_record["decision"] == "approve"
    assert review_record["reviewer_id"] == str(owner.id)
    review_read_response = api_client.get(f"/api/v1/runs/{run_id}/review")
    assert review_read_response.status_code == 200
    assert review_read_response.json()["id"] == review_record["id"]
    duplicate_review_response = api_client.post(
        f"/api/v1/runs/{run_id}/review",
        json={"decision": "reject", "comment": "A later conflicting decision."},
    )
    assert duplicate_review_response.status_code == 409
    review_events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run_id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert review_events[-1].event_type == "review.approve"
    db_session.expire(run)
    assert run.status == "completed"


class FailingPlannerModel:
    """A planner fake used to verify safe worker failure handling."""

    def create_plan(self, *, objective_id: UUID, objective: str) -> TaskPlan:
        del objective_id, objective
        raise ValueError("Provider detail must not be persisted as an event.")


def test_worker_records_planning_failure_without_exposing_provider_error(
    db_session: Session,
) -> None:
    owner_id, run = create_queued_run(db_session)
    worker_sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(worker_sessions, FailingPlannerModel(), owner_id=owner_id)

    assert worker.run_once()
    db_session.expire(run)
    assert run.status == "needs_investigation"
    last_event = db_session.scalar(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence.desc())
    )
    assert last_event is not None
    assert last_event.event_type == "run.planning_failed"
    assert "Provider detail" not in last_event.summary


def test_repository_inspection_failure_marks_run_for_investigation(
    db_session: Session,
) -> None:
    owner_id, run = create_queued_run(db_session)
    seed_demo_agents(db_session)
    worker_sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(
        worker_sessions,
        DeterministicFakePlannerModel(),
        owner_id=owner_id,
        repository_reader=FailingRepositoryReader(),
    )

    assert worker.run_once()
    db_session.expire(run)
    assert run.status == "needs_investigation"
    inspection_task = db_session.scalar(
        select(TaskRecord).where(
            TaskRecord.run_id == run.id,
            TaskRecord.required_capabilities.contains(["python.inspect"]),
        )
    )
    assert inspection_task is not None
    assert inspection_task.status == "failed"
    last_event = db_session.scalar(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence.desc())
    )
    assert last_event is not None
    assert last_event.event_type == "repository.inspection_failed"
    assert "provider response detail" not in last_event.summary.lower()


def test_cancellation_is_idempotent_and_preserves_events(db_session: Session) -> None:
    from aetherforge_api.cancellation import cancel_run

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
    import pytest
    from aetherforge_api.cancellation import CancellationConflict, cancel_run

    owner_id, run = create_queued_run(db_session)
    assert cancel_run(db_session, owner_id=uuid4(), run_id=run.id) is None
    run.status = "completed"
    db_session.flush()
    with pytest.raises(CancellationConflict):
        cancel_run(db_session, owner_id=owner_id, run_id=run.id)
    assert run.status == "completed"


def test_cancellation_stops_assigned_work_after_inspection(db_session: Session) -> None:
    from aetherforge_api.cancellation import cancel_run

    owner_id, run = create_queued_run(db_session)
    seed_demo_agents(db_session)
    sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(
        sessions,
        DeterministicFakePlannerModel(),
        owner_id=owner_id,
        repository_reader=FakeRepositoryReader(),
    )
    assert worker.run_once()
    db_session.expire_all()
    cancel_run(db_session, owner_id=owner_id, run_id=run.id)
    tasks = db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run.id)).all()
    assert {task.status for task in tasks} == {"completed", "cancelled"}
    assignments = db_session.scalars(
        select(TaskAssignmentRecord).where(TaskAssignmentRecord.run_id == run.id)
    ).all()
    assert {assignment.status for assignment in assignments} == {"completed", "cancelled"}
    assert all(assignment.ended_at is not None for assignment in assignments)


class ScriptedClock:
    """Advance the worker's clock without sleeping."""

    def __init__(self, readings: list[float]) -> None:
        self.readings = iter(readings)

    def __call__(self) -> float:
        return next(self.readings)


def test_worker_discards_plan_after_deadline(db_session: Session) -> None:
    owner_id, run = create_queued_run(db_session)
    sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(
        sessions,
        DeterministicFakePlannerModel(),
        owner_id=owner_id,
        repository_reader=FakeRepositoryReader(),
        clock=ScriptedClock([0, 300]),
    )
    assert worker.run_once()
    db_session.expire_all()
    assert run.status == "failed"
    assert run.ended_at is not None
    assert db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run.id)).all() == []
    events = db_session.scalars(
        select(RunEventRecord)
        .where(RunEventRecord.run_id == run.id)
        .order_by(RunEventRecord.sequence)
    ).all()
    assert events[-1].event_type == "run.timed_out"


def test_worker_discards_inspection_after_deadline(db_session: Session) -> None:
    owner_id, run = create_queued_run(db_session)
    seed_demo_agents(db_session)
    sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    worker = RunWorker(
        sessions,
        DeterministicFakePlannerModel(),
        owner_id=owner_id,
        repository_reader=FakeRepositoryReader(),
        clock=ScriptedClock([0, 1, 2, 301]),
    )
    assert worker.run_once()
    db_session.expire_all()
    assert run.status == "failed"
    assert (
        db_session.scalars(select(EvidenceRecord).where(EvidenceRecord.run_id == run.id)).all()
        == []
    )
    tasks = db_session.scalars(select(TaskRecord).where(TaskRecord.run_id == run.id)).all()
    assert len(tasks) == 3
    assert all(task.status == "cancelled" for task in tasks)
    assignments = db_session.scalars(
        select(TaskAssignmentRecord).where(TaskAssignmentRecord.run_id == run.id)
    ).all()
    assert all(item.status == "cancelled" and item.ended_at is not None for item in assignments)


def test_timeout_preserves_cancellation_and_is_idempotent(db_session: Session) -> None:
    from aetherforge_api.cancellation import cancel_run
    from aetherforge_api.runtime_limits import expire_worker_run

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
    from aetherforge_api.event_history import read_event_page
    from aetherforge_api.run_store import append_run_event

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
    import pytest
    from aetherforge_api.event_history import read_event_page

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
