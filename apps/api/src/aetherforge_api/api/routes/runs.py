"""Run submission and read routes for the controlled local demo identity."""

from typing import Annotated
from uuid import UUID, uuid4

from aetherforge_core.domain.objective import Objective
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.risk.routing import SPECIALISTS
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from aetherforge_api.accounts import current_subject
from aetherforge_api.catalog import approved_repair_cases, bundled_risk_cases
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.event_history import read_event_page
from aetherforge_api.own_agents import chosen_agents
from aetherforge_api.repo_source import RepositoryError, parse_repository_url
from aetherforge_api.review_store import get_run_review_decision
from aetherforge_api.run_store import (
    count_recent_runs,
    create_follow_up_run,
    create_question_run,
    create_risk_run,
    create_run,
    get_active_owner_id,
    get_run,
    has_follow_up,
    list_runs,
)
from aetherforge_api.runtime_limits import lacks_worker
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.run import (
    QuestionRunCreateRequest,
    RiskRunCreateRequest,
    RunCreateRequest,
    RunEventResponse,
    RunResponse,
)
from aetherforge_api.settings import settings
from aetherforge_api.worker_trigger import restart_hosted_worker, start_hosted_worker

# Every one of these capabilities has a backup agent to recruit.
SIMULATED_FAILURES = frozenset(SPECIALISTS)

router = APIRouter(prefix="/runs", tags=["runs"])


def _enforce_quota(session: Session, owner_id: UUID) -> None:
    """Keep one account from using up the shared model quota."""
    if settings.auth_mode != "accounts":
        return
    if count_recent_runs(session, owner_id=owner_id) >= settings.daily_run_limit:
        raise HTTPException(status_code=429, detail="Daily run limit reached. Try tomorrow.")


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
    if not settings.repair_enabled:
        raise HTTPException(status_code=503, detail="Code repair is not available on this host.")
    if request.case_id and request.case_id not in {case.id for case in approved_repair_cases()}:
        raise HTTPException(status_code=404, detail="Approved repair case not found.")
    try:
        owner_id = get_active_owner_id(session, current_subject())
        if owner_id is None:
            raise HTTPException(status_code=404, detail="Repository not found.")
        _enforce_quota(session, owner_id)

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
            options={"case_id": request.case_id} if request.case_id else {},
        )
        response = RunResponse.model_validate(run)
        session.commit()
        start_hosted_worker()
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


@router.post(
    "/risk",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def submit_risk_run(
    request: RiskRunCreateRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> RunResponse:
    """Queue an investigation of one bundled fictional case."""
    case = next((item for item in bundled_risk_cases() if item.id == request.case_id), None)
    owner_id = get_active_owner_id(session, current_subject())
    if case is None or owner_id is None:
        raise HTTPException(status_code=404, detail="Fictional risk case not found.")
    if request.simulate_failure and request.simulate_failure not in SIMULATED_FAILURES:
        raise HTTPException(status_code=422, detail="That failure cannot be simulated.")
    _enforce_quota(session, owner_id)
    options: dict[str, object] = {"case_id": case.id}
    if request.simulate_failure:
        options["simulate_failure"] = request.simulate_failure
    run = create_risk_run(
        session,
        owner_id=owner_id,
        signal=case.signal,
        limits=RunLimits(
            max_duration_seconds=request.limits.max_duration_seconds,
            max_retries=request.limits.max_retries,
            max_tool_calls=request.limits.max_tool_calls,
        ),
        options=options,
    )
    response = RunResponse.model_validate(run)
    session.commit()
    start_hosted_worker()
    return response


@router.post(
    "/question",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def submit_question_run(
    request: QuestionRunCreateRequest,
    session: Annotated[Session, Depends(get_db_session)],
) -> RunResponse:
    """Queue a swarm that answers a question about a public GitHub repository."""
    try:
        owner, name = parse_repository_url(request.repository_url)
    except RepositoryError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    owner_id = get_active_owner_id(session, current_subject())
    if owner_id is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    _enforce_quota(session, owner_id)
    options: dict[str, object] = {"repository_url": f"https://github.com/{owner}/{name}"}
    if request.agent_ids:
        wanted = tuple(dict.fromkeys(str(item) for item in request.agent_ids))
        if len(chosen_agents(session, owner_id=owner_id, wanted=wanted)) != len(wanted):
            raise HTTPException(status_code=404, detail="One of your agents was not found.")
        options["agent_ids"] = list(wanted)
    run = create_question_run(
        session,
        owner_id=owner_id,
        question=request.question,
        limits=RunLimits(
            max_duration_seconds=request.limits.max_duration_seconds,
            max_retries=request.limits.max_retries,
            max_tool_calls=request.limits.max_tool_calls,
        ),
        options=options,
    )
    response = RunResponse.model_validate(run)
    session.commit()
    start_hosted_worker()
    return response


@router.post(
    "/{run_id}/follow-up",
    response_model=RunResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def submit_follow_up(
    run_id: UUID,
    session: Annotated[Session, Depends(get_db_session)],
) -> RunResponse:
    """Start a new swarm from a reviewer's request for further investigation."""
    owner_id = get_active_owner_id(session, current_subject())
    parent = (
        get_run(session, owner_id=owner_id, run_id=run_id, lock=True)
        if owner_id is not None
        else None
    )
    if owner_id is None or parent is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    review = get_run_review_decision(session, owner_id=owner_id, run_id=run_id)
    if review is None or review.decision != "investigate":
        raise HTTPException(
            status_code=409, detail="Only a run sent back for investigation can be continued."
        )
    if has_follow_up(session, run_id):
        raise HTTPException(status_code=409, detail="A follow-up run already exists.")
    _enforce_quota(session, owner_id)
    run = create_follow_up_run(session, parent=parent, reviewer_note=review.comment)
    response = RunResponse.model_validate(run)
    session.commit()
    start_hosted_worker()
    return response


@router.get("", response_model=list[RunResponse])
def read_runs(
    session: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RunResponse]:
    """List recent runs for the configured local demo owner."""
    owner_id = get_active_owner_id(session, current_subject())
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
    background: BackgroundTasks,
) -> RunResponse:
    """Return a run only when it belongs to the configured local demo owner."""
    owner_id = get_active_owner_id(session, current_subject())
    run = get_run(session, owner_id=owner_id, run_id=run_id) if owner_id is not None else None
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    if settings.worker_job_id and lacks_worker(run):
        # Azure did not start the worker, or stopped it in the middle of the run.
        background.add_task(restart_hosted_worker)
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
    owner_id = get_active_owner_id(session, current_subject())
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
