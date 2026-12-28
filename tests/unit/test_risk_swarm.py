"""The fictional risk investigation: teams, evidence, conflict, failure, and routing."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.risk.catalog import RiskCase, load_cases
from aetherforge_core.risk.routing import KeywordRouter, RoutingDecision, TeamRouter
from aetherforge_core.risk.workflow import RiskReport, investigate, staff
from aetherforge_core.swarm.contracts import SwarmOutcome
from aetherforge_core.swarm.memory_journal import MemoryJournal
from aetherforge_core.swarm.registry import SwarmRegistry

from tests.support import ROOT

CASES = {case.id: case for case in load_cases(ROOT / "evaluation/risk_cases.json")}
INCIDENT = CASES["synthetic-incident-001"]
VENDOR = CASES["synthetic-vendor-001"]


def solve(
    case: RiskCase,
    *,
    failure: str | None = None,
    router: TeamRouter | None = None,
    without: str | None = None,
) -> tuple[RiskReport, SwarmOutcome, str]:
    journal = MemoryJournal()

    def available(card: AgentCard) -> bool:
        return without not in card.capabilities

    report, outcome = investigate(
        case,
        objective_id=uuid4(),
        registry=SwarmRegistry(staff(case, None, failure), is_available=available),
        journal=journal,
        router=router or KeywordRouter(),
    )
    return report, outcome, "\n".join(entry.summary for entry in journal.entries)


def team(outcome: SwarmOutcome) -> set[str]:
    return {item.capability for item in outcome.findings}


def test_each_case_gets_its_own_team() -> None:
    teams = {case.id: team(solve(case)[1]) for case in CASES.values()}
    assert len({frozenset(item) for item in teams.values()}) == 3
    assert "risk.thirdparty" in teams["synthetic-vendor-001"]
    assert "risk.thirdparty" not in teams["synthetic-policy-001"]
    assert all(len(item) >= 4 for item in teams.values())


def test_unapproved_evidence_never_reaches_a_finding() -> None:
    report, outcome, _ = solve(INCIDENT)
    hidden = next(item for item in INCIDENT.evidence if not item.approved)
    everything = report.model_dump_json() + "".join(
        item.finding.summary + str(item.finding.citations) for item in outcome.findings
    )
    assert hidden.id not in everything
    assert hidden.statement not in everything


def test_contradiction_lowers_confidence_and_triggers_a_revision() -> None:
    report, outcome, _ = solve(INCIDENT)
    assert report.status == "awaiting_review"
    assert report.confidence == "moderate"
    assert "approved records contradict each other" in report.confidence_reasons
    assert {"inc-event-2", "inc-event-3"} <= {
        name for item in report.contradictions for name in item.evidence_ids
    }
    assert sum(item.capability == "risk.analyze" for item in outcome.findings) == 2
    calm, _, _ = solve(CASES["synthetic-policy-001"])
    assert not calm.contradictions
    assert calm.confidence == "high"


@pytest.mark.parametrize("capability", ["risk.incident", "risk.control"])
def test_failed_specialist_is_replaced_and_the_report_says_so(capability: str) -> None:
    report, outcome, audit = solve(INCIDENT, failure=capability)
    assert report.status == "awaiting_review"
    assert capability in team(outcome)
    assert report.confidence == "low"
    assert any("replaced" in issue for issue in report.issues)
    assert "simulated on purpose" in audit


def test_missing_analyst_escalates_to_a_person() -> None:
    report, _, audit = solve(INCIDENT, without="risk.analyze")
    assert report.status == "needs_investigation"
    assert report.insight is None
    assert "risk.analyze" in audit


def test_router_failure_falls_back_to_the_keyword_rules() -> None:
    class Broken:
        def route(self, signal: str, statements: tuple[str, ...]) -> RoutingDecision:
            raise OSError("adapter offline")

    report, outcome, audit = solve(VENDOR, router=Broken())
    assert report.status == "awaiting_review"
    assert "risk.thirdparty" in team(outcome)
    assert "adapter offline" not in audit


def test_routing_decision_rejects_unknown_or_repeated_specialists() -> None:
    for names in ((), ("risk.admin",), ("risk.policy", "risk.policy")):
        with pytest.raises(ValueError):
            RoutingDecision(names, "test", "test")


def test_catalog_rejects_duplicate_case_ids(tmp_path: Path) -> None:
    rows = json.loads((ROOT / "evaluation/risk_cases.json").read_text(encoding="utf-8"))
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([rows[0], rows[0]]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_cases(path)
