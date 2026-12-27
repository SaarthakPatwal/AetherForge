"""Read-only API for the bundled fictional risk investigations."""

from pathlib import Path
from typing import Literal

from aetherforge_core.risk_catalog import load_cases
from aetherforge_core.risk_demo import RiskReport, default_registry, investigate
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/risk-demo", tags=["synthetic risk demo"])
DATASET = Path(__file__).resolve().parents[6] / "evaluation" / "risk_cases.json"


class CaseSummary(BaseModel):
    id: str
    scenario: Literal["incident", "policy"]
    signal: str


@router.get("/cases", response_model=list[CaseSummary])
def list_risk_cases() -> list[CaseSummary]:
    """List only bundled synthetic cases; no user-supplied evidence is accepted."""
    return [
        CaseSummary(id=case.id, scenario=case.scenario, signal=case.signal)
        for case in load_cases(DATASET)
    ]


@router.get("/cases/{case_id}/report", response_model=RiskReport)
def get_risk_report(case_id: str) -> RiskReport:
    """Recruit a fresh temporary team and return its provisional findings."""
    case = next((item for item in load_cases(DATASET) if item.id == case_id), None)
    if case is None:
        raise HTTPException(status_code=404, detail="Synthetic case not found.")
    return investigate(case, default_registry())
