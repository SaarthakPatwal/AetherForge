"""Owner-scoped human review endpoints for repair runs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.review_store import (
    ReviewDecisionConflict,
    get_run_review_decision,
    record_review_decision,
)
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.review_decision import (
    ReviewDecisionCreateRequest,
    ReviewDecisionResponse,
)
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["human review"])


@router.post(
    "/{run_id}/review",
    response_model=ReviewDecisionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def submit_review_decision(
    run_id: UUID,
    request: ReviewDecisionCreateRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> ReviewDecisionResponse:
    """Record an owner's one-time human decision; never apply a patch."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    try:
        record = (
            record_review_decision(
                session,
                owner_id=owner_id,
                run_id=run_id,
                decision=request.decision,
                comment=request.comment,
            )
            if owner_id is not None
            else None
        )
        if record is None:
            session.rollback()
            raise HTTPException(status_code=404, detail="Run not found.")
        response = ReviewDecisionResponse.model_validate(record)
        session.commit()
        return response
    except ReviewDecisionConflict as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from None
    except HTTPException:
        raise
    except Exception:
        session.rollback()
        raise


@router.get(
    "/{run_id}/review",
    response_model=ReviewDecisionResponse,
    responses={404: {"model": ErrorResponse}},
)
def read_review_decision(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> ReviewDecisionResponse:
    """Read the owner's audit record for a human review decision."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    record = (
        get_run_review_decision(session, owner_id=owner_id, run_id=run_id)
        if owner_id is not None
        else None
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Review decision not found.")
    return ReviewDecisionResponse.model_validate(record)
