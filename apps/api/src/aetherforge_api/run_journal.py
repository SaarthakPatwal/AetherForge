"""PostgreSQL implementation of the swarm journal.

Each method commits its own short transaction while holding the run's row lock.
If a person cancelled the run, it expired, or another worker took it over, the
next write raises ``SwarmStopped``, so late agent work is never recorded.
"""

import hashlib
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_assignment import TaskAssignment
from aetherforge_core.domain.task_dependency import TaskDependency
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.repair.sandbox import COMMAND_PROFILE
from aetherforge_core.swarm.contracts import (
    AgentOutput,
    CallRecord,
    Finding,
    Progress,
    Selection,
    SwarmStopped,
    skipped_issue,
)
from aetherforge_core.swarm.memory_journal import (
    describe_assignment,
    describe_call,
    describe_completion,
    describe_failure,
    describe_recruitment,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from aetherforge_api.checkpoint_store import (
    save_failure,
    save_follow_up,
    save_progress,
    save_recruitment,
    save_skip,
)
from aetherforge_api.models import (
    AgentCallRecord,
    AutomatedReviewRecord,
    EvidenceRecord,
    FindingRecord,
    PatchProposalRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskRecord,
    TestExecutionRecord,
)
from aetherforge_api.patch_validation import validate_unified_diff
from aetherforge_api.run_store import append_run_event
from aetherforge_api.task_store import add_task_dependency, assign_task_to_agent, create_task

_ACTIVE = {"planning", "executing"}


class PostgresJournal:
    """Persist every swarm transition for one claimed run."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        owner_id: UUID,
        run_id: UUID,
        worker_token: UUID | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._owner_id = owner_id
        self._run_id = run_id
        self._worker_token = worker_token

    def event(self, event_type: str, summary: str) -> None:
        with self._active_run() as (session, _):
            self._append(session, event_type, summary)

    def plan_recorded(self, plan: TaskPlan) -> None:
        with self._active_run() as (session, run):
            for task in plan.tasks:
                create_task(session, owner_id=self._owner_id, run_id=self._run_id, task=task)
            for dependency in plan.dependencies:
                add_task_dependency(
                    session, owner_id=self._owner_id, run_id=self._run_id, dependency=dependency
                )
            run.status = "executing"
            self._append(
                session, "plan.recorded", f"The coordinator planned {len(plan.tasks)} tasks."
            )

    def tasks_added(
        self,
        tasks: tuple[Task, ...],
        dependencies: tuple[tuple[UUID, UUID], ...],
        requested_by: str,
        reason: str,
    ) -> None:
        with self._active_run() as (session, run):
            for task in tasks:
                create_task(session, owner_id=self._owner_id, run_id=self._run_id, task=task)
            for dependent, prerequisite in dependencies:
                add_task_dependency(
                    session,
                    owner_id=self._owner_id,
                    run_id=self._run_id,
                    dependency=TaskDependency(dependent, prerequisite),
                )
            save_recruitment(run)
            self._append(
                session, "recruitment.granted", describe_recruitment(tasks, requested_by, reason)
            )

    def assigned(self, task: Task, selection: Selection) -> None:
        card = selection.agent.card
        with self._active_run() as (session, _):
            assign_task_to_agent(
                session,
                owner_id=self._owner_id,
                run_id=self._run_id,
                assignment=TaskAssignment(uuid4(), task.id, card.id, card.version),
                selection_reason=selection.reason,
                summary=describe_assignment(task, selection),
            )

    def started(self, task: Task, card: AgentCard) -> None:
        with self._active_run() as (session, _):
            record = self._task(session, task.id, "assigned")
            record.status = "running"
            record.attempt_count += 1
            self._append(session, "task.started", f"{card.name} started '{task.title}'.")

    def called(self, task: Task, card: AgentCard, record: CallRecord) -> None:
        with self._active_run() as (session, _):
            session.add(
                AgentCallRecord(
                    run_id=self._run_id,
                    task_id=task.id,
                    agent_name=card.name,
                    kind=record.kind,
                    name=record.name[:200],
                    succeeded=record.succeeded,
                    duration_ms=record.duration_ms,
                    input_tokens=record.input_tokens,
                    output_tokens=record.output_tokens,
                    detail=record.detail[:500],
                )
            )
            self._append(session, f"{record.kind}.called", describe_call(card, record))

    def completed(self, task: Task, card: AgentCard, output: AgentOutput) -> None:
        finding = output.finding
        with self._active_run() as (session, run):
            self._finish(session, task.id, "completed")
            session.add_all(
                EvidenceRecord(
                    run_id=self._run_id,
                    task_id=task.id,
                    citation_id=item.id,
                    kind=item.kind,
                    source_ref=item.source,
                    summary=item.statement,
                    content_hash=item.content_hash,
                    details=item.details,
                )
                for item in output.evidence
            )
            session.add(
                FindingRecord(
                    run_id=self._run_id,
                    task_id=task.id,
                    agent_id=card.id,
                    agent_name=card.name,
                    agent_version=card.version,
                    execution_mode=card.execution_mode.value,
                    kind=finding.kind,
                    summary=finding.summary,
                    citations=list(finding.citations),
                    confidence=finding.confidence,
                    # Diffs and logs live in their own tables.
                    data={
                        key: value
                        for key, value in finding.data.items()
                        if key not in {"diff", "baseline", "patched", "failure_output"}
                    },
                    created_at=datetime.now(UTC),
                )
            )
            self._save_repair_artifacts(session, run, task, card, finding)
            save_follow_up(run, task.id, output)
            self._append(session, "task.completed", describe_completion(card, output))

    def failed(self, task: Task, card: AgentCard, reason: str, will_retry: bool) -> None:
        with self._active_run() as (session, run):
            self._finish(session, task.id, "failed")
            if will_retry:
                self._task(session, task.id, "failed").status = "pending"
            save_failure(run, task, card, reason, will_retry)
            self._append(session, "task.failed", describe_failure(task, card, reason, will_retry))

    def skipped(self, task: Task, reason: str) -> None:
        with self._active_run() as (session, run):
            self._task(session, task.id, "pending").status = "failed"
            save_skip(run, task, reason)
            self._append(session, "task.skipped", skipped_issue(task, reason))

    def checkpoint(self, progress: Progress) -> None:
        with self._active_run() as (_, run):
            save_progress(run, progress)

    def finish(self, status: str, report: dict[str, object]) -> None:
        """Stop at the human checkpoint, or dissolve the swarm for investigation."""
        with self._active_run() as (session, run):
            run.status = status
            run.report = report
            if status == "awaiting_review":
                self._append(
                    session, "run.awaiting_review", "The result is ready for a human decision."
                )
                return
            cancel_open_work(session, self._run_id)
            run.ended_at = datetime.now(UTC)
            self._append(
                session, "swarm.dissolved", "The swarm was dissolved; a person must investigate."
            )

    def _save_repair_artifacts(
        self, session: Session, run: RunRecord, task: Task, card: AgentCard, finding: Finding
    ) -> None:
        if finding.kind == "evidence" and "revision" in finding.data:
            run.base_revision = str(finding.data["revision"])
        elif finding.kind == "patch":
            diff = validate_unified_diff(str(finding.data["diff"]))
            session.add(
                PatchProposalRecord(
                    id=uuid4(),
                    run_id=self._run_id,
                    task_id=task.id,
                    base_revision=str(finding.data["base_revision"]),
                    summary=finding.summary[:500],
                    diff=diff,
                    diff_hash=hashlib.sha256(diff.encode()).hexdigest(),
                    status="proposed",
                    created_at=datetime.now(UTC),
                )
            )
        elif finding.kind == "test_result":
            for phase in ("baseline", "patched"):
                result = cast(dict[str, object], finding.data[phase])
                session.add(
                    TestExecutionRecord(
                        run_id=self._run_id,
                        phase=phase,
                        command_profile=COMMAND_PROFILE,
                        exit_code=result["exit_code"],
                        duration_ms=result["duration_ms"],
                        output=str(result["output"])[-8192:],
                        image_digest=str(finding.data["image"]),
                        created_at=datetime.now(UTC),
                    )
                )
                session.flush()
        elif finding.kind == "review":
            proposal_id = session.scalar(
                select(PatchProposalRecord.id)
                .where(PatchProposalRecord.run_id == self._run_id)
                .order_by(PatchProposalRecord.created_at.desc())
                .limit(1)
            )
            session.add(
                AutomatedReviewRecord(
                    run_id=self._run_id,
                    proposal_id=proposal_id,
                    reviewer_model=f"{card.name} ({card.execution_mode.value})",
                    verdict=finding.data["verdict"],
                    summary=finding.summary[:1000],
                )
            )

    @contextmanager
    def _active_run(self) -> Generator[tuple[Session, RunRecord]]:
        with self._session_factory.begin() as session:
            run = session.scalar(
                select(RunRecord)
                .where(RunRecord.id == self._run_id, RunRecord.owner_id == self._owner_id)
                .with_for_update()
            )
            if run is None or run.status not in _ACTIVE:
                raise SwarmStopped("The run is no longer active.")
            if run.worker_token != self._worker_token:
                raise SwarmStopped("Another worker continues this run.")
            run.worker_seen_at = datetime.now(UTC)
            yield session, run

    def _task(self, session: Session, task_id: UUID, status: str) -> TaskRecord:
        record = session.get(TaskRecord, task_id)
        if record is None or record.run_id != self._run_id or record.status != status:
            raise RuntimeError("The task is not in the expected state.")
        return record

    def _finish(self, session: Session, task_id: UUID, status: str) -> None:
        self._task(session, task_id, "running").status = status
        assignment = session.scalars(
            select(TaskAssignmentRecord).where(
                TaskAssignmentRecord.task_id == task_id,
                TaskAssignmentRecord.status == "assigned",
            )
        ).one()
        assignment.status = status
        assignment.ended_at = datetime.now(UTC)
        session.flush()

    def _append(self, session: Session, event_type: str, summary: str) -> None:
        session.flush()
        event = append_run_event(
            session,
            run_id=self._run_id,
            owner_id=self._owner_id,
            event_type=event_type,
            summary=summary,
        )
        if event is None:
            raise SwarmStopped("The run's owner is no longer active.")


def cancel_open_work(session: Session, run_id: UUID) -> None:
    """Release unfinished tasks and assignments when a swarm ends early."""
    for task in session.scalars(
        select(TaskRecord).where(
            TaskRecord.run_id == run_id,
            TaskRecord.status.in_(["pending", "assigned", "running", "blocked"]),
        )
    ):
        task.status = "cancelled"
    for assignment in session.scalars(
        select(TaskAssignmentRecord).where(
            TaskAssignmentRecord.run_id == run_id, TaskAssignmentRecord.status == "assigned"
        )
    ):
        assignment.status = "cancelled"
        assignment.ended_at = datetime.now(UTC)
    session.flush()
