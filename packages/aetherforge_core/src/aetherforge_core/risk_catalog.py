"""Validate and load versioned synthetic risk cases for local demonstrations."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter

from aetherforge_core.risk_demo import RiskCase, RiskEvidence


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["event", "control", "policy", "challenge"]
    statement: str
    approved: bool = True


class CaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    scenario: Literal["incident", "policy"]
    signal: str
    evidence: tuple[EvidenceInput, ...]


def load_cases(path: Path) -> tuple[RiskCase, ...]:
    """Reject malformed cases and duplicate case IDs before any investigation."""
    inputs = TypeAdapter(list[CaseInput]).validate_json(path.read_bytes())
    cases = tuple(
        RiskCase(
            item.id,
            item.scenario,
            item.signal,
            tuple(RiskEvidence(**evidence.model_dump()) for evidence in item.evidence),
        )
        for item in inputs
    )
    if len({case.id for case in cases}) != len(cases):
        raise ValueError("Synthetic risk case IDs must be unique.")
    return cases
