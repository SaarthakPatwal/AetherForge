"""Dynamic synthetic swarm selection, evidence limits, and human decision tests."""

from dataclasses import replace
from uuid import UUID

from aetherforge_core.risk_demo import (
    AgentFinding,
    EvidenceAgent,
    RiskCase,
    RiskEvidence,
    RiskRegistry,
    Scenario,
    default_registry,
    investigate,
    record_human_decision,
)


def case(scenario: Scenario) -> RiskCase:
    return RiskCase(
        "synthetic-case",
        scenario,
        "A synthetic risk signal",
        (
            RiskEvidence("event-1", "event", "A synthetic event occurred."),
            RiskEvidence("control-1", "control", "A synthetic control was checked."),
            RiskEvidence("policy-1", "policy", "A synthetic policy applies."),
            RiskEvidence("challenge-1", "challenge", "Evidence narrows the scope."),
            RiskEvidence("unapproved-1", "event", "Unreviewed allegation.", approved=False),
        ),
    )


def test_different_questions_recruit_different_four_agent_teams() -> None:
    registry = default_registry()
    incident = investigate(case("incident"), registry)
    policy = investigate(case("policy"), registry)

    assert incident.status == policy.status == "awaiting_review"
    assert len(incident.recruited_agents) == len(policy.recruited_agents) == 4
    assert "Incident analyst" in incident.recruited_agents
    assert "Policy analyst" not in incident.recruited_agents
    assert "Policy analyst" in policy.recruited_agents
    assert "Incident analyst" not in policy.recruited_agents
    assert incident.contradictions == ("Evidence narrows the scope.",)
    assert "A synthetic event occurred" in next(
        finding.summary for finding in incident.findings if finding.capability == "risk.analyze"
    )
    assert incident.confidence == "limited"
    assert all("unapproved-1" not in finding.evidence_ids for finding in incident.findings)
    assert incident.dissolved is False
    assert record_human_decision(incident, "approve").dissolved is True


def test_missing_capability_stops_recruitment_without_an_insight() -> None:
    registry = RiskRegistry(
        tuple(agent for agent in default_registry().agents if agent.card.name != "Policy analyst")
    )
    report = investigate(case("policy"), registry)
    assert report.status == "needs_investigation"
    assert report.findings == ()
    assert "risk.policy" in report.unresolved_questions[0]
    assert report.dissolved is True


class RogueEvidenceAgent:
    card = EvidenceAgent.card
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        del case, evidence, prior
        return AgentFinding("risk.evidence", "Cites forbidden data.", ("unapproved-1",))


class FailingEvidenceAgent:
    card = EvidenceAgent.card
    available = True

    def execute(
        self, case: RiskCase, evidence: tuple[RiskEvidence, ...], prior: tuple[AgentFinding, ...]
    ) -> AgentFinding:
        del case, evidence, prior
        raise OSError("Untrusted tool detail must not appear in a report.")


class BackupEvidenceAgent(EvidenceAgent):
    card = replace(EvidenceAgent.card, id=UUID(int=1), name="Backup evidence retrieval")


class PrimaryFailingEvidenceAgent(FailingEvidenceAgent):
    card = replace(EvidenceAgent.card, id=UUID(int=2), name="A failing evidence agent")


class FailingBackupEvidenceAgent(FailingEvidenceAgent):
    card = BackupEvidenceAgent.card


class PrimaryRogueEvidenceAgent(RogueEvidenceAgent):
    card = replace(EvidenceAgent.card, id=UUID(int=3), name="A rogue evidence agent")


def test_failed_specialist_recruits_one_backup_and_continues() -> None:
    agents = (PrimaryFailingEvidenceAgent(), BackupEvidenceAgent()) + default_registry().agents[1:]
    report = investigate(case("incident"), RiskRegistry(agents))
    assert report.status == "awaiting_review"
    assert report.recruited_agents[0] == "Backup evidence retrieval"
    assert len(report.findings) == 4
    assert any("recruited backup" in event for event in report.audit)
    assert "Untrusted tool detail" not in str(report)


def test_failed_backup_stops_after_one_retry() -> None:
    agents = (PrimaryFailingEvidenceAgent(), FailingBackupEvidenceAgent()) + (
        default_registry().agents[1:]
    )
    report = investigate(case("incident"), RiskRegistry(agents))
    assert report.status == "needs_investigation"
    assert report.dissolved is True
    assert report.findings == ()
    assert "Untrusted tool detail" not in str(report)


def test_unauthorized_citation_does_not_trigger_backup() -> None:
    agents = (PrimaryRogueEvidenceAgent(), BackupEvidenceAgent()) + default_registry().agents[1:]
    report = investigate(case("incident"), RiskRegistry(agents))
    assert report.status == "needs_investigation"
    assert not any("recruited backup" in event for event in report.audit)


def test_unauthorized_agent_citation_stops_execution() -> None:
    agents = (RogueEvidenceAgent(),) + default_registry().agents[1:]
    report = investigate(case("incident"), RiskRegistry(agents))
    assert report.status == "needs_investigation"
    assert report.dissolved is True
    assert report.findings == ()


def test_missing_essential_evidence_stops_before_analysis() -> None:
    incomplete = RiskCase(
        "incomplete",
        "policy",
        "Synthetic policy concern",
        (RiskEvidence("event-1", "event", "An event occurred."),),
    )
    report = investigate(incomplete, default_registry())
    assert report.status == "needs_investigation"
    assert report.findings == ()
    assert "policy" in report.unresolved_questions[0]


def test_failed_agent_escalates_without_exposing_exception_text() -> None:
    agents = (FailingEvidenceAgent(),) + default_registry().agents[1:]
    report = investigate(case("incident"), RiskRegistry(agents))
    assert report.status == "needs_investigation"
    assert report.dissolved is True
    assert "Untrusted tool detail" not in str(report)
