"""Cancellation endpoint for the controlled run owner."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from aetherforge_api.cancellation import CancellationConflict, cancel_run
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.run import RunResponse
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("/{run_id}/cancel", response_model=RunResponse)
def cancel_owned_run(
    run_id: UUID, session: Annotated[Session, Depends(get_db_session)]
) -> RunResponse:
    """Cancel an owned run and preserve completed work and audit history."""
    try:
        owner_id = get_active_owner_id(session, settings.demo_owner_subject)
        run = cancel_run(session, owner_id=owner_id, run_id=run_id) if owner_id else None
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found.")
        response = RunResponse.model_validate(run)
        session.commit()
        return response
    except CancellationConflict as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from None
    except Exception:
        session.rollback()
        raise
