"""Owner-scoped endpoints for recording and reading unapplied patch proposals."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.patch_proposal_store import (
    PatchProposalConflict,
    create_patch_proposal,
    list_run_patch_proposals,
)
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.patch_proposal import (
    PatchProposalCreateRequest,
    PatchProposalResponse,
)
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["patch proposals"])


@router.post(
    "/{run_id}/patch-proposals",
    response_model=PatchProposalResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def submit_patch_proposal(
    run_id: UUID,
    request: PatchProposalCreateRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> PatchProposalResponse:
    """Record a validated diff for human review without applying or executing it."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    try:
        proposal = (
            create_patch_proposal(
                session,
                owner_id=owner_id,
                run_id=run_id,
                task_id=request.task_id,
                base_revision=request.base_revision,
                summary=request.summary,
                diff=request.diff,
            )
            if owner_id is not None
            else None
        )
        if proposal is None:
            session.rollback()
            raise HTTPException(status_code=404, detail="Run not found.")
        response = PatchProposalResponse.model_validate(proposal)
        session.commit()
        return response
    except PatchProposalConflict as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from None
    except HTTPException:
        raise
    except Exception:
        session.rollback()
        raise


@router.get(
    "/{run_id}/patch-proposals",
    response_model=list[PatchProposalResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_run_patch_proposals(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> list[PatchProposalResponse]:
    """List unapplied patch proposals for an owned run."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    records = (
        list_run_patch_proposals(session, owner_id=owner_id, run_id=run_id)
        if owner_id is not None
        else None
    )
    if records is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return [PatchProposalResponse.model_validate(record) for record in records]
