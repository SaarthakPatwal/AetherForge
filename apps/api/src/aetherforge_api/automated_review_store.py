"""Persistence and owner-scoped retrieval for advisory reviews."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.automated_reviewer import ReviewAssessment
from aetherforge_api.models import (
    AutomatedReviewRecord,
    PatchProposalRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskRecord,
)
from aetherforge_api.run_store import append_run_event
from aetherforge_api.task_readiness import prerequisites_complete


def save_automated_review(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    proposal_id: UUID,
    reviewer_model: str,
    assessment: ReviewAssessment,
) -> AutomatedReviewRecord:
    proposal = session.scalar(
        select(PatchProposalRecord.id)
        .join(RunRecord, PatchProposalRecord.run_id == RunRecord.id)
        .where(
            PatchProposalRecord.id == proposal_id,
            PatchProposalRecord.run_id == run_id,
            RunRecord.owner_id == owner_id,
        )
    )
    if proposal is None:
        raise ValueError("Review proposal must belong to the owned run.")
    review_task = session.scalar(
        select(TaskRecord)
        .where(
            TaskRecord.run_id == run_id,
            TaskRecord.status == "assigned",
            TaskRecord.required_capabilities.contains(["python.review"]),
        )
        .order_by(TaskRecord.created_at, TaskRecord.id)
        .limit(1)
        .with_for_update(of=TaskRecord)
    )
    if review_task is None or not prerequisites_complete(
        session, run_id=run_id, task_id=review_task.id
    ):
        raise ValueError("An eligible review task with complete prerequisites is required.")
    assignment = session.scalar(
        select(TaskAssignmentRecord)
        .where(
            TaskAssignmentRecord.run_id == run_id,
            TaskAssignmentRecord.task_id == review_task.id,
            TaskAssignmentRecord.status == "assigned",
        )
        .limit(1)
        .with_for_update(of=TaskAssignmentRecord)
    )
    if assignment is None:
        raise ValueError("An active review assignment is required.")
    review_task.status = "completed"
    assignment.status = "completed"
    assignment.ended_at = datetime.now(UTC)
    row = AutomatedReviewRecord(
        run_id=run_id,
        proposal_id=proposal_id,
        reviewer_model=reviewer_model,
        verdict=assessment.verdict,
        summary=assessment.summary,
    )
    session.add(row)
    session.flush()
    task_event = append_run_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="task.completed",
        summary="The assigned reviewer recorded an advisory finding.",
    )
    review_event = append_run_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="repair.reviewed",
        summary=f"Automated review: {assessment.verdict}. Human decision required.",
    )
    if task_event is None or review_event is None:
        raise RuntimeError("Run disappeared before review events were recorded.")
    return row


def list_automated_reviews(
    session: Session, *, owner_id: UUID, run_id: UUID
) -> list[AutomatedReviewRecord] | None:
    if (
        session.scalar(
            select(RunRecord.id).where(RunRecord.id == run_id, RunRecord.owner_id == owner_id)
        )
        is None
    ):
        return None
    return list(
        session.scalars(
            select(AutomatedReviewRecord)
            .where(AutomatedReviewRecord.run_id == run_id)
            .order_by(AutomatedReviewRecord.created_at, AutomatedReviewRecord.id)
        )
    )
