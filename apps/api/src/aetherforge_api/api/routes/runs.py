"""Run submission and read routes for the controlled local demo identity."""

from typing import Annotated
from uuid import UUID, uuid4

from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from aetherforge_api.dependencies import get_db_session
from aetherforge_api.event_history import read_event_page
from aetherforge_api.run_store import (
    create_run,
    get_active_owner_id,
    get_run,
    list_runs,
)
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.run import RunCreateRequest, RunEventResponse, RunResponse
from aetherforge_api.settings import settings

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post(
    "",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}},
)
def submit_run(
    request: RunCreateRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> RunResponse:
    """Create a run for the configured demo owner and commit at the API boundary."""
    try:
        owner_id = get_active_owner_id(session, settings.demo_owner_subject)
        if owner_id is None:
            raise HTTPException(status_code=404, detail="Repository not found.")

        run = create_run(
            session,
            owner_id=owner_id,
            objective=Objective(
                id=uuid4(),
                repository_id=request.repository_id,
                description=request.objective,
            ),
            limits=RunLimits(
                max_duration_seconds=request.limits.max_duration_seconds,
                max_retries=request.limits.max_retries,
                max_tool_calls=request.limits.max_tool_calls,
            ),
        )
        response = RunResponse.model_validate(run)
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except ValueError:
        session.rollback()
        raise HTTPException(status_code=404, detail="Repository not found.") from None
    except Exception:
        session.rollback()
        raise
    return response


@router.get("", response_model=list[RunResponse])
def read_runs(
    session: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RunResponse]:
    """List recent runs for the configured local demo owner."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    if owner_id is None:
        return []
    runs = list_runs(session, owner_id=owner_id, limit=limit, offset=offset)
    return [RunResponse.model_validate(run) for run in runs]


@router.get(
    "/{run_id}",
    response_model=RunResponse,
    responses={404: {"model": ErrorResponse}},
)
def read_run(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> RunResponse:
    """Return a run only when it belongs to the configured local demo owner."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    run = get_run(session, owner_id=owner_id, run_id=run_id) if owner_id is not None else None
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return RunResponse.model_validate(run)


@router.get(
    "/{run_id}/events",
    response_model=list[RunEventResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_run_events(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
    after_sequence: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[RunEventResponse]:
    """Read a bounded event page; resume with the last returned sequence."""
    owner_id = get_active_owner_id(session, settings.demo_owner_subject)
    events = (
        read_event_page(
            session, owner_id=owner_id, run_id=run_id, after_sequence=after_sequence, limit=limit
        )
        if owner_id is not None
        else None
    )
    if events is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    return [RunEventResponse.model_validate(event) for event in events]
