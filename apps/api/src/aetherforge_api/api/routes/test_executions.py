"""Owner-scoped baseline and patched test evidence route."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.test_execution import TestExecutionResponse
from aetherforge_api.settings import settings
from aetherforge_api.test_execution_store import list_test_executions

router = APIRouter(prefix="/runs", tags=["tests"])


@router.get(
    "/{run_id}/tests",
    response_model=list[TestExecutionResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_test_evidence(
    run_id: UUID, session: Annotated[Session, Depends(get_db_session)]
) -> list[TestExecutionResponse]:
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    rows = list_test_executions(session, owner_id=owner_id, run_id=run_id) if owner_id else None
    if rows is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return [TestExecutionResponse.model_validate(row) for row in rows]
