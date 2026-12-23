"""Owner-scoped advisory review endpoint."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from aetherforge_api.automated_review_store import list_automated_reviews
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.automated_review import AutomatedReviewResponse
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["automated reviews"])


@router.get(
    "/{run_id}/automated-reviews",
    response_model=list[AutomatedReviewResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_automated_reviews(
    run_id: UUID, session: Annotated[Session, Depends(get_db_session)]
) -> list[AutomatedReviewResponse]:
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    rows = list_automated_reviews(session, owner_id=owner_id, run_id=run_id) if owner_id else None
    if rows is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return [AutomatedReviewResponse.model_validate(row) for row in rows]
