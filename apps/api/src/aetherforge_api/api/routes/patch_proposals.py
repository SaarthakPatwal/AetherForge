"""Owner-scoped endpoints for reading unapplied patch proposals."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.patch_proposal_store import list_run_patch_proposals
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.patch_proposal import PatchProposalResponse
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["patch proposals"])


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
