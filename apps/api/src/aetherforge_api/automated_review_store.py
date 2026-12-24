"""Persistence and owner-scoped retrieval for advisory reviews."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.automated_reviewer import ReviewAssessment
from aetherforge_api.models import AutomatedReviewRecord, PatchProposalRecord, RunRecord
from aetherforge_api.run_store import append_run_event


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
    row = AutomatedReviewRecord(
        run_id=run_id,
        proposal_id=proposal_id,
        reviewer_model=reviewer_model,
        verdict=assessment.verdict,
        summary=assessment.summary,
    )
    session.add(row)
    session.flush()
    append_run_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="repair.reviewed",
        summary=f"Automated review: {assessment.verdict}. Human decision required.",
    )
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
