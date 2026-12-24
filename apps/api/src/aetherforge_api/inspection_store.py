"""Transaction-neutral persistence for read-only repository inspection."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    EvidenceRecord,
    RepositoryRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskRecord,
    UserRecord,
)
from aetherforge_api.repository_inspection import EvidenceDraft, RepositorySnapshot
from aetherforge_api.run_store import append_run_event
from aetherforge_api.task_readiness import prerequisites_complete


@dataclass(frozen=True, slots=True)
class InspectionContext:
    """Owner-scoped identifiers and metadata needed outside the DB transaction."""

    owner_id: UUID
    run_id: UUID
    task_id: UUID
    assignment_id: UUID
    provider_repo_id: str
    ref: str
    objective: str


def start_repository_inspection(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> InspectionContext | None:
    """Mark the assigned inspection task running and return its approved source."""
    run = session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            RunRecord.status == "executing",
            UserRecord.status == "active",
        )
        .with_for_update(of=RunRecord)
    )
    if run is None:
        return None
    repository = session.scalar(
        select(RepositoryRecord).where(
            RepositoryRecord.id == run.repository_id,
            RepositoryRecord.owner_id == owner_id,
            RepositoryRecord.status == "active",
        )
    )
    if repository is None:
        return None
    task = session.scalar(
        select(TaskRecord)
        .where(
            TaskRecord.run_id == run_id,
            TaskRecord.status == "assigned",
            TaskRecord.required_capabilities.contains(["python.inspect"]),
        )
        .order_by(TaskRecord.created_at, TaskRecord.id)
        .with_for_update(of=TaskRecord)
    )
    if task is None:
        return None
    if not prerequisites_complete(session, run_id=run_id, task_id=task.id):
        return None
    assignment = session.scalar(
        select(TaskAssignmentRecord)
        .where(
            TaskAssignmentRecord.run_id == run_id,
            TaskAssignmentRecord.task_id == task.id,
            TaskAssignmentRecord.status == "assigned",
        )
        .order_by(TaskAssignmentRecord.assigned_at.desc())
        .with_for_update(of=TaskAssignmentRecord)
    )
    if assignment is None:
        return None

    task.status = "running"
    session.flush()
    _append_event(
        session,
        run=run,
        event_type="task.started",
        summary="The assigned agent began bounded read-only repository inspection.",
    )
    return InspectionContext(
        owner_id=owner_id,
        run_id=run_id,
        task_id=task.id,
        assignment_id=assignment.id,
        provider_repo_id=repository.provider_repo_id,
        ref=run.base_revision or repository.default_ref,
        objective=run.objective,
    )


def complete_repository_inspection(
    session: Session,
    *,
    context: InspectionContext,
    snapshot: RepositorySnapshot,
    evidence_drafts: tuple[EvidenceDraft, ...],
) -> int:
    """Save evidence references and complete the inspection task atomically."""
    run = _locked_run(session, owner_id=context.owner_id, run_id=context.run_id)
    if run is None or run.status != "executing":
        raise ValueError("Active inspection run not found.")
    task = session.scalar(
        select(TaskRecord)
        .where(
            TaskRecord.id == context.task_id,
            TaskRecord.run_id == context.run_id,
            TaskRecord.status == "running",
        )
        .with_for_update(of=TaskRecord)
    )
    assignment = session.scalar(
        select(TaskAssignmentRecord)
        .where(
            TaskAssignmentRecord.id == context.assignment_id,
            TaskAssignmentRecord.task_id == context.task_id,
            TaskAssignmentRecord.run_id == context.run_id,
            TaskAssignmentRecord.status == "assigned",
        )
        .with_for_update(of=TaskAssignmentRecord)
    )
    if task is None or assignment is None:
        raise ValueError("Active inspection assignment not found.")

    run.base_revision = snapshot.revision
    task.status = "completed"
    assignment.status = "completed"
    assignment.ended_at = datetime.now(UTC)
    session.add_all(
        EvidenceRecord(
            id=draft.evidence.id,
            run_id=context.run_id,
            task_id=context.task_id,
            kind=draft.evidence.kind,
            source_ref=draft.evidence.source,
            summary=draft.evidence.summary,
            content_hash=draft.content_hash,
            details=draft.details,
        )
        for draft in evidence_drafts
    )
    session.flush()
    _append_event(
        session,
        run=run,
        event_type="repository.inspection_completed",
        summary=f"Read-only inspection recorded {len(evidence_drafts)} evidence references.",
    )
    _append_event(
        session,
        run=run,
        event_type="task.completed",
        summary="The repository inspection task completed.",
    )
    return len(evidence_drafts)


def fail_repository_inspection(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    task_id: UUID | None,
    assignment_id: UUID | None,
) -> bool:
    """Record a safe failure state after a repository read cannot complete."""
    run = _locked_run(session, owner_id=owner_id, run_id=run_id)
    if run is None or run.status != "executing":
        return False
    if task_id is not None:
        task = session.scalar(
            select(TaskRecord)
            .where(TaskRecord.id == task_id, TaskRecord.run_id == run_id)
            .with_for_update(of=TaskRecord)
        )
        if task is not None and task.status == "running":
            task.status = "failed"
    if assignment_id is not None:
        assignment = session.scalar(
            select(TaskAssignmentRecord)
            .where(
                TaskAssignmentRecord.id == assignment_id,
                TaskAssignmentRecord.run_id == run_id,
            )
            .with_for_update(of=TaskAssignmentRecord)
        )
        if assignment is not None and assignment.status == "assigned":
            assignment.status = "failed"
            assignment.ended_at = datetime.now(UTC)

    run.status = "needs_investigation"
    session.flush()
    _append_event(
        session,
        run=run,
        event_type="repository.inspection_failed",
        summary="The approved repository could not be inspected within policy limits.",
    )
    return True


def _locked_run(session: Session, *, owner_id: UUID, run_id: UUID) -> RunRecord | None:
    """Load an active owner's run under a row lock."""
    return session.scalar(
        select(RunRecord)
        .join(UserRecord, RunRecord.owner_id == UserRecord.id)
        .where(
            RunRecord.id == run_id,
            RunRecord.owner_id == owner_id,
            UserRecord.status == "active",
        )
        .with_for_update(of=RunRecord)
    )


def _append_event(
    session: Session,
    *,
    run: RunRecord,
    event_type: str,
    summary: str,
) -> None:
    """Append an event in the same transaction as inspection state changes."""
    event = append_run_event(
        session,
        run_id=run.id,
        owner_id=run.owner_id,
        event_type=event_type,
        summary=summary,
    )
    if event is None:
        raise RuntimeError("Run disappeared before its inspection event could be recorded.")
