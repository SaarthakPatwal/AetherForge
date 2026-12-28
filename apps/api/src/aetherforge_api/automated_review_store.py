"""Owner-scoped reads of advisory agent reviews."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import AutomatedReviewRecord
from aetherforge_api.run_store import get_run


def list_automated_reviews(
    session: Session, *, owner_id: UUID, run_id: UUID
) -> list[AutomatedReviewRecord] | None:
    """Return reviews in creation order, or ``None`` when the run is not visible."""
    if get_run(session, owner_id=owner_id, run_id=run_id) is None:
        return None
    return list(
        session.scalars(
            select(AutomatedReviewRecord)
            .where(AutomatedReviewRecord.run_id == run_id)
            .order_by(AutomatedReviewRecord.created_at, AutomatedReviewRecord.id)
        )
    )
