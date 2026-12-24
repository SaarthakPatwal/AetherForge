"""Owner-scoped persistence operations for unapplied patch proposals."""

import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    EvidenceRecord,
    PatchProposalRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskRecord,
    UserRecord,
)
from aetherforge_api.run_store import append_run_event
from aetherforge_api.task_readiness import prerequisites_complete


class PatchProposalConflict(ValueError):
    """Raised when the run or repair assignment is not ready for a proposal."""


def create_patch_proposal(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    task_id: UUID,
    base_revision: str,
    summary: str,
    diff: str,
) -> PatchProposalRecord | None:
    """Persist an owner proposal only for an assigned repair task and pinned run."""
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
    if run.status != "executing":
        raise PatchProposalConflict("This run is not accepting a patch proposal.")
    if run.base_revision is None or run.base_revision != base_revision:
        raise PatchProposalConflict("Patch base revision does not match the inspected run.")

    repair_task = session.scalar(
        select(TaskRecord)
        .where(
            TaskRecord.id == task_id,
            TaskRecord.run_id == run_id,
            TaskRecord.status == "assigned",
            TaskRecord.required_capabilities.contains(["python.repair"]),
        )
        .with_for_update(of=TaskRecord)
    )
    if repair_task is None:
        raise PatchProposalConflict("An assigned repair task is required for this proposal.")
    if not prerequisites_complete(session, run_id=run_id, task_id=task_id):
        raise PatchProposalConflict("Repair task prerequisites are not complete.")
    assignment = session.scalar(
        select(TaskAssignmentRecord)
        .where(
            TaskAssignmentRecord.run_id == run_id,
            TaskAssignmentRecord.task_id == task_id,
            TaskAssignmentRecord.status == "assigned",
        )
        .order_by(TaskAssignmentRecord.assigned_at.desc())
        .limit(1)
        .with_for_update(of=TaskAssignmentRecord)
    )
    inspected_evidence_id = session.scalar(
        select(EvidenceRecord.id)
        .join(TaskRecord, EvidenceRecord.task_id == TaskRecord.id)
        .where(
            EvidenceRecord.run_id == run_id,
            TaskRecord.required_capabilities.contains(["python.inspect"]),
            TaskRecord.status == "completed",
        )
        .limit(1)
    )
    if assignment is None or inspected_evidence_id is None:
        raise PatchProposalConflict(
            "A completed inspection and active repair assignment are required."
        )

    proposal = PatchProposalRecord(
        id=uuid4(),
        run_id=run_id,
        task_id=task_id,
        base_revision=base_revision,
        summary=summary,
        diff=diff,
        diff_hash=hashlib.sha256(diff.encode("utf-8")).hexdigest(),
        status="proposed",
    )
    repair_task.status = "completed"
    assignment.status = "completed"
    assignment.ended_at = datetime.now(UTC)
    run.status = "awaiting_review"
    session.add(proposal)
    session.flush()
    event = append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type="patch.proposed",
        summary="A bounded patch proposal was recorded for human inspection.",
    )
    if event is None:
        raise RuntimeError("Run disappeared before its patch proposal event was recorded.")
    task_event = append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type="task.completed",
        summary="The repair task submitted a patch proposal for human inspection.",
    )
    if task_event is None:
        raise RuntimeError("Run disappeared before its repair task completion was recorded.")
    review_event = append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type="run.awaiting_review",
        summary="The patch proposal is ready for a human decision.",
    )
    if review_event is None:
        raise RuntimeError("Run disappeared before its review state was recorded.")
    return proposal


def list_run_patch_proposals(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> tuple[PatchProposalRecord, ...] | None:
    """List proposals for an active owner's run, or hide the run with ``None``."""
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
        select(PatchProposalRecord)
        .where(PatchProposalRecord.run_id == run_id)
        .order_by(PatchProposalRecord.created_at, PatchProposalRecord.id)
    )
    return tuple(session.scalars(statement).all())
