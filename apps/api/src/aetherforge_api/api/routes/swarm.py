"""Read routes for the swarm's findings, calls, cases, and runtime status."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.accounts import current_subject
from aetherforge_api.catalog import approved_repair_cases, bundled_risk_cases
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.model_gateway import AdapterRouter
from aetherforge_api.models import AgentCallRecord, FindingRecord
from aetherforge_api.run_store import get_active_owner_id, get_run
from aetherforge_api.schemas.errors import ErrorResponse
from aetherforge_api.schemas.swarm import (
    AgentCallResponse,
    FindingResponse,
    RepairCaseResponse,
    RiskCaseResponse,
    RuntimeResponse,
)
from aetherforge_api.settings import settings

router = APIRouter(tags=["swarm"])


def _require_run(session: Session, run_id: UUID) -> None:
    owner_id = get_active_owner_id(session, current_subject())
    if owner_id is None or get_run(session, owner_id=owner_id, run_id=run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found.")


@router.get(
    "/runs/{run_id}/findings",
    response_model=list[FindingResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_findings(
    run_id: UUID, session: Annotated[Session, Depends(get_db_session)]
) -> list[FindingResponse]:
    """List the typed findings agents exchanged, in order."""
    _require_run(session, run_id)
    rows = session.scalars(
        select(FindingRecord)
        .where(FindingRecord.run_id == run_id)
        .order_by(FindingRecord.created_at, FindingRecord.id)
    )
    return [FindingResponse.model_validate(row) for row in rows]


@router.get(
    "/runs/{run_id}/calls",
    response_model=list[AgentCallResponse],
    responses={404: {"model": ErrorResponse}},
)
def read_calls(
    run_id: UUID, session: Annotated[Session, Depends(get_db_session)]
) -> list[AgentCallResponse]:
    """List audited tool and model calls with their cost."""
    _require_run(session, run_id)
    rows = session.scalars(
        select(AgentCallRecord)
        .where(AgentCallRecord.run_id == run_id)
        .order_by(AgentCallRecord.created_at, AgentCallRecord.id)
    )
    return [AgentCallResponse.model_validate(row) for row in rows]


@router.get("/repair-cases", response_model=list[RepairCaseResponse])
def read_repair_cases() -> list[RepairCaseResponse]:
    """List the approved cases whose patches may be executed in the sandbox."""
    return [
        RepairCaseResponse(
            id=case.id,
            title=case.title,
            objective=case.objective,
            target=case.target,
            has_recorded_fix=case.reference_diff is not None,
            is_local_project=case.project is not None,
        )
        for case in approved_repair_cases()
    ]


@router.get("/risk-cases", response_model=list[RiskCaseResponse])
def read_risk_cases() -> list[RiskCaseResponse]:
    """List bundled fictional cases without exposing withheld records."""
    return [
        RiskCaseResponse(
            id=case.id,
            title=case.title,
            signal=case.signal,
            approved_records=len(case.approved_evidence()),
            withheld_records=len(case.evidence) - len(case.approved_evidence()),
        )
        for case in bundled_risk_cases()
    ]


@router.get("/runtime", response_model=RuntimeResponse)
def read_runtime() -> RuntimeResponse:
    """Report the configured model and whether the fine-tuned router answers."""
    router_ready = bool(settings.router_url) and AdapterRouter(settings.router_url or "").is_ready()
    return RuntimeResponse(
        model_provider=settings.model_provider,
        model_name=settings.model_name,
        model_is_local=settings.model_provider == "ollama",
        embedding_model=settings.embedding_model,
        source_may_leave_machine=settings.allow_source_egress
        and settings.model_provider in {"groq", "openai", "openrouter"},
        router_configured=settings.router_url is not None,
        router_ready=router_ready,
        repair_enabled=settings.repair_enabled,
        worker_starts_itself=settings.worker_job_id is not None
        or settings.worker_dispatch_token is not None,
    )
