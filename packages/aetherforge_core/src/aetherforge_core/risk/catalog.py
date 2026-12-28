"""Validated, versioned fictional risk cases. No real data is accepted."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from aetherforge_core.swarm.contracts import EvidenceItem

EvidenceKind = Literal["event", "control", "policy", "vendor"]


class RiskEvidence(BaseModel):
    """One fictional record and any records it is known to conflict with."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1, max_length=64)
    kind: EvidenceKind
    source: str = Field(min_length=1, max_length=200)
    statement: str = Field(min_length=1, max_length=600)
    approved: bool = True
    contradicts: tuple[str, ...] = ()


class Relationship(BaseModel):
    """A fictional link between a process, application, control, or supplier."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str
    relation: str
    object: str
    evidence_id: str


class RiskCase(BaseModel):
    """A bundled signal with its evidence and entity relationships."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    signal: str = Field(min_length=1, max_length=600)
    evidence: tuple[RiskEvidence, ...]
    relationships: tuple[Relationship, ...] = ()

    @model_validator(mode="after")
    def check_references(self) -> RiskCase:
        ids = [item.id for item in self.evidence]
        if len(ids) != len(set(ids)):
            raise ValueError("Risk evidence IDs must be unique within a case.")
        references = {other for item in self.evidence for other in item.contradicts}
        references |= {item.evidence_id for item in self.relationships}
        if not references <= set(ids):
            raise ValueError("A risk case references evidence it does not contain.")
        return self

    def approved_evidence(self) -> tuple[RiskEvidence, ...]:
        return tuple(item for item in self.evidence if item.approved)

    def approved_items(self) -> tuple[EvidenceItem, ...]:
        """The evidence boundary: unapproved records never leave this method."""
        return tuple(
            EvidenceItem(item.id, item.kind, item.source, item.statement)
            for item in self.approved_evidence()
        )

    def contradictions(self) -> tuple[tuple[str, str], ...]:
        """Recorded conflicts in which both sides are approved evidence."""
        approved = {item.id for item in self.approved_evidence()}
        return tuple(
            (item.id, other)
            for item in self.evidence
            for other in item.contradicts
            if item.id in approved and other in approved
        )


def load_cases(path: Path) -> tuple[RiskCase, ...]:
    """Reject malformed cases and duplicate case IDs before any investigation."""
    cases = tuple(TypeAdapter(list[RiskCase]).validate_json(path.read_bytes()))
    if len({case.id for case in cases}) != len(cases):
        raise ValueError("Synthetic risk case IDs must be unique.")
    return cases


def find_case(path: Path, case_id: str) -> RiskCase | None:
    return next((case for case in load_cases(path) if case.id == case_id), None)
