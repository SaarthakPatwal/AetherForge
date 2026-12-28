"""Stateless, rule-based replay of the fictional cases for the public showcase."""

from pathlib import Path
from uuid import uuid4

from aetherforge_core.risk.catalog import find_case, load_cases
from aetherforge_core.risk.routing import KeywordRouter
from aetherforge_core.risk.workflow import RiskReport, investigate, staff
from aetherforge_core.swarm.memory_journal import MemoryJournal
from aetherforge_core.swarm.registry import SwarmRegistry
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/risk-demo", tags=["synthetic risk demo"])
DATASET = Path(__file__).resolve().parents[6] / "evaluation" / "risk_cases.json"


class CaseSummary(BaseModel):
    id: str
    title: str
    signal: str


class ReplayFinding(BaseModel):
    agent: str
    summary: str
    citations: list[str]


class Replay(BaseModel):
    report: RiskReport
    findings: list[ReplayFinding]
    audit: list[str]


@router.get("/cases", response_model=list[CaseSummary])
def list_risk_cases() -> list[CaseSummary]:
    """List only bundled synthetic cases; no user-supplied evidence is accepted."""
    return [
        CaseSummary(id=case.id, title=case.title, signal=case.signal)
        for case in load_cases(DATASET)
    ]


@router.get("/cases/{case_id}/report", response_model=Replay)
def get_risk_report(case_id: str) -> Replay:
    """Assemble a fresh in-memory swarm and return its provisional report."""
    case = find_case(DATASET, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Synthetic case not found.")
    journal = MemoryJournal()
    report, outcome = investigate(
        case,
        objective_id=uuid4(),
        registry=SwarmRegistry(staff(case, None)),
        journal=journal,
        router=KeywordRouter(),
    )
    return Replay(
        report=report,
        findings=[
            ReplayFinding(
                agent=item.agent_name,
                summary=item.finding.summary,
                citations=list(item.finding.citations),
            )
            for item in outcome.findings
        ],
        audit=[entry.summary for entry in journal.entries],
    )
