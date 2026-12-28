"""Owner-scoped persistence for one human decision per run."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    PatchProposalRecord,
    ReviewDecisionRecord,
    RunRecord,
    UserRecord,
)
from aetherforge_api.run_store import append_run_event

_FINAL_STATUS = {
    "approve": "completed",
    "reject": "failed",
    "investigate": "needs_investigation",
}


class ReviewDecisionConflict(ValueError):
    """Raised when a run is not ready for a new human decision."""


def record_review_decision(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
    decision: str,
    comment: str,
) -> ReviewDecisionRecord | None:
    """Record one decision for an owned run awaiting human review."""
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
    if run.status != "awaiting_review":
        raise ReviewDecisionConflict("This run is not awaiting a human review decision.")
    proposal_id = session.scalar(
        select(PatchProposalRecord.id)
        .where(PatchProposalRecord.run_id == run_id)
        .order_by(PatchProposalRecord.created_at.desc())
        .limit(1)
    )
    if run.workflow == "repair" and proposal_id is None:
        raise ReviewDecisionConflict("A patch proposal is required before review.")

    record = ReviewDecisionRecord(
        id=uuid4(),
        run_id=run_id,
        reviewer_id=owner_id,
        decision=decision,
        comment=comment,
    )
    run.status = _FINAL_STATUS[decision]
    run.ended_at = datetime.now(UTC)
    session.add(record)
    session.flush()
    event = append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type=f"review.{decision}",
        summary=f"The human reviewer recorded: {decision}.",
    )
    if event is None:
        raise RuntimeError("Run disappeared before its review event was recorded.")
    append_run_event(
        session,
        run_id=run_id,
        owner_id=owner_id,
        event_type="swarm.dissolved",
        summary="The temporary swarm was dissolved; its record is kept.",
    )
    return record


def get_run_review_decision(
    session: Session,
    *,
    owner_id: UUID,
    run_id: UUID,
) -> ReviewDecisionRecord | None:
    """Return a review decision only for the active run owner."""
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
    return session.scalar(select(ReviewDecisionRecord).where(ReviewDecisionRecord.run_id == run_id))
