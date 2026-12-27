"""Deterministic, synthetic risk-swarm demonstration with typed evidence boundaries."""

from dataclasses import dataclass, replace
from typing import Literal, Protocol
from uuid import UUID, uuid5

from aetherforge_core.domain.agent_card import AgentCard

Scenario = Literal["incident", "policy"]
Decision = Literal["approve", "reject", "investigate"]


@dataclass(frozen=True, slots=True)
class RiskEvidence:
    id: str
    kind: Literal["event", "control", "policy", "challenge"]
    statement: str
    approved: bool = True

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.statement.strip():
            raise ValueError("Evidence ID and statement are required.")


@dataclass(frozen=True, slots=True)
class RiskCase:
    id: str
    scenario: Scenario
    signal: str
    evidence: tuple[RiskEvidence, ...]

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.signal.strip():
            raise ValueError("Risk case ID and signal are required.")
        ids = [item.id for item in self.evidence]
        if len(ids) != len(set(ids)):
            raise ValueError("Risk evidence IDs must be unique within a case.")


@dataclass(frozen=True, slots=True)
class AgentFinding:
    capability: str
    summary: str
    evidence_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.capability.strip() or not self.summary.strip():
            raise ValueError("Agent finding capability and summary are required.")


@dataclass(frozen=True, slots=True)
class RiskReport:
    case_id: str
    signal: str
    status: Literal["awaiting_review", "needs_investigation", "completed", "failed"]
    recruited_agents: tuple[str, ...]
    findings: tuple[AgentFinding, ...]
    contradictions: tuple[str, ...]
    unresolved_questions: tuple[str, ...]
    confidence: Literal["limited", "moderate"]
    audit: tuple[str, ...]
    dissolved: bool = False


class RiskAgent(Protocol):
    card: AgentCard
    available: bool

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding: ...


def _card(name: str, capability: str) -> AgentCard:
    return AgentCard(
        id=uuid5(UUID("9efc9b36-b1de-4b77-9a69-09cf6c602b42"), capability),
        name=name,
        version="1.0.0",
        capabilities=(capability,),
        allowed_tools=("synthetic-evidence.read",),
    )


class EvidenceAgent:
    card = _card("Evidence retrieval", "risk.evidence")
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        del case, prior
        return AgentFinding(
            "risk.evidence",
            f"Retrieved {len(evidence)} approved synthetic evidence items.",
            tuple(item.id for item in evidence),
        )


class IncidentAgent:
    card = _card("Incident analyst", "risk.incident")
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        del case, prior
        relevant = tuple(item for item in evidence if item.kind in {"event", "control"})
        return AgentFinding(
            "risk.incident",
            "Incident and control records indicate a bounded operational risk signal.",
            tuple(item.id for item in relevant),
        )


class PolicyAgent:
    card = _card("Policy analyst", "risk.policy")
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        del case, prior
        relevant = tuple(item for item in evidence if item.kind in {"event", "policy"})
        return AgentFinding(
            "risk.policy",
            "The observed event should be compared with the documented policy.",
            tuple(item.id for item in relevant),
        )


class AnalysisAgent:
    card = _card("Risk analyst", "risk.analyze")
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        cited = tuple(dict.fromkeys(item for finding in prior for item in finding.evidence_ids))
        primary = [
            item.statement for item in evidence if item.kind in {"event", "control", "policy"}
        ]
        summary = (
            f"Provisional {case.scenario} risk for human review: {case.signal}. "
            f"Approved basis: {'; '.join(primary)[:500]}"
        )
        return AgentFinding(
            "risk.analyze",
            summary,
            cited,
        )


class ChallengeAgent:
    card = _card("Evidence challenger", "risk.challenge")
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        del case, prior
        challenges = tuple(item for item in evidence if item.kind == "challenge")
        return AgentFinding(
            "risk.challenge",
            "Counterevidence limits the scope of the provisional insight.",
            tuple(item.id for item in challenges),
        )


class RiskRegistry:
    def __init__(self, agents: tuple[RiskAgent, ...]) -> None:
        self.agents = agents

    def candidates(self, capability: str) -> tuple[RiskAgent, ...]:
        """Return available specialists in stable order for bounded failover."""
        return tuple(
            sorted(
                (
                    agent
                    for agent in self.agents
                    if agent.available and capability in agent.card.capabilities
                ),
                key=lambda agent: (agent.card.name, str(agent.card.id)),
            )
        )

    def select(self, capability: str) -> RiskAgent | None:
        candidates = self.candidates(capability)
        return candidates[0] if candidates else None


def default_registry() -> RiskRegistry:
    return RiskRegistry(
        (EvidenceAgent(), IncidentAgent(), PolicyAgent(), AnalysisAgent(), ChallengeAgent())
    )


def investigate(case: RiskCase, registry: RiskRegistry) -> RiskReport:
    """Recruit a temporary team, exchange findings, and stop at human review."""
    capabilities = (
        "risk.evidence",
        "risk.incident" if case.scenario == "incident" else "risk.policy",
        "risk.analyze",
        "risk.challenge",
    )
    selected = tuple(registry.select(capability) for capability in capabilities)
    missing = tuple(
        capability for capability, agent in zip(capabilities, selected) if agent is None
    )
    if missing:
        return RiskReport(
            case.id,
            case.signal,
            "needs_investigation",
            (),
            (),
            (),
            (f"Missing capabilities: {', '.join(missing)}",),
            "limited",
            ("Recruitment stopped because required capabilities were unavailable.",),
            True,
        )
    approved = tuple(item for item in case.evidence if item.approved)
    audit = [
        f"Recruited {agent.card.name} for {capability}."
        for capability, agent in zip(capabilities, selected)
        if agent is not None
    ]
    audit.append(f"Authorized {len(approved)} of {len(case.evidence)} synthetic evidence items.")
    required_kinds = {"event", "control"} if case.scenario == "incident" else {"event", "policy"}
    missing_kinds = sorted(required_kinds - {item.kind for item in approved})
    if missing_kinds:
        return RiskReport(
            case.id,
            case.signal,
            "needs_investigation",
            tuple(agent.card.name for agent in selected if agent),
            (),
            (),
            (f"Missing approved evidence kinds: {', '.join(missing_kinds)}",),
            "limited",
            tuple(audit + ["Execution stopped because essential evidence was missing."]),
            True,
        )
    findings: list[AgentFinding] = []
    allowed_ids = {item.id for item in approved}
    recruited_names = [agent.card.name for agent in selected if agent is not None]
    try:
        for index, (capability, agent) in enumerate(zip(capabilities, selected)):
            if agent is None:
                raise RuntimeError("A selected agent disappeared.")
            try:
                finding = agent.execute(case, approved, tuple(findings))
            except Exception:
                # Retry only execution failures. Invalid citations are a hard stop.
                backups = [
                    candidate
                    for candidate in registry.candidates(capability)
                    if candidate.card.id != agent.card.id
                ]
                if not backups:
                    raise
                backup = backups[0]
                audit.append(f"{agent.card.name} failed; recruited backup {backup.card.name}.")
                recruited_names[index] = backup.card.name
                agent = backup
                finding = agent.execute(case, approved, tuple(findings))
            if (
                finding.capability != capability
                or not set(finding.evidence_ids) <= allowed_ids
                or (finding.capability == "risk.analyze" and not finding.evidence_ids)
            ):
                raise ValueError("Agent result exceeded its authorized evidence boundary.")
            findings.append(finding)
            audit.append(
                f"{agent.card.name} submitted a finding with {len(finding.evidence_ids)} citations."
            )
    except Exception:
        return RiskReport(
            case.id,
            case.signal,
            "needs_investigation",
            tuple(recruited_names),
            tuple(findings),
            (),
            ("An agent failed or cited unauthorized evidence.",),
            "limited",
            tuple(audit + ["Execution stopped for investigation."]),
            True,
        )
    challenges = tuple(item.statement for item in approved if item.kind == "challenge")
    questions = ("What additional approved evidence would confirm the full scope?",)
    if not any(item.kind == "event" for item in approved):
        questions += ("No approved event record supports the signal.",)
    return RiskReport(
        case.id,
        case.signal,
        "awaiting_review",
        tuple(recruited_names),
        tuple(findings),
        challenges,
        questions,
        "limited" if challenges or len(approved) < 2 else "moderate",
        tuple(audit + ["Provisional insight sent to human review."]),
    )


def record_human_decision(report: RiskReport, decision: Decision) -> RiskReport:
    if report.status != "awaiting_review":
        raise ValueError("Only a report awaiting review can be decided.")
    status: Literal["completed", "failed", "needs_investigation"]
    if decision == "approve":
        status = "completed"
    elif decision == "reject":
        status = "failed"
    else:
        status = "needs_investigation"
    return replace(
        report,
        status=status,
        dissolved=True,
        audit=report.audit + (f"Human decision: {decision}; temporary swarm dissolved.",),
    )
