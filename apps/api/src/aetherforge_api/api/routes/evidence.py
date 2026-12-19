"""Owner-scoped evidence inspection routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.evidence_store import list_run_evidence
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.evidence import EvidenceResponse
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["evidence"])


@router.get(
    "/{run_id}/evidence",
    response_model=list[EvidenceResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_run_evidence(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> list[EvidenceResponse]:
    """List safe source references for a run owned by the local demo identity."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    records = (
        list_run_evidence(session, owner_id=owner_id, run_id=run_id)
        if owner_id is not None
        else None
    )
    if records is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return [EvidenceResponse.model_validate(record) for record in records]
