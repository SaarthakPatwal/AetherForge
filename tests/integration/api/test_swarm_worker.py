"""Whole runs through the public API, the worker, and PostgreSQL, with a scripted model."""

import os
from collections.abc import Callable
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from aetherforge_api.models import AgentCardRecord
from aetherforge_api.registry import completion_rates
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.run_store import get_active_owner_id
from aetherforge_api.seed_agents import seed_demo_agents
from aetherforge_api.settings import settings
from aetherforge_api.worker import RunWorker
from aetherforge_core.swarm.contracts import ModelUnavailable
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from tests.support import (
    RIGHT_FIX,
    WRONG_FIX,
    ScriptedModel,
    repair_answers,
    scripted_verifier,
)

LIMITS = {"max_duration_seconds": 300, "max_retries": 3, "max_tool_calls": 30}
CAPPED = scripted_verifier(lambda diff: "min(cap" in diff)


class Workspace:
    """One isolated owner with seeded agents and the bundled repository."""

    def __init__(self, client: TestClient, session: Session, owner_id: UUID) -> None:
        self.client = client
        self.session = session
        self.owner_id = owner_id
        self.sessions = sessionmaker(
            bind=session.connection(),
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

    def post(self, path: str, body: dict[str, Any] | None = None, status: int = 201) -> Any:
        response = self.client.post(f"/api/v1{path}", json=body)
        assert response.status_code == status, response.text
        return response.json()

    def get(self, path: str) -> Any:
        response = self.client.get(f"/api/v1{path}")
        assert response.status_code == 200, response.text
        return response.json()

    def repair(self, objective: str, **extra: Any) -> str:
        (repository,) = self.get("/repositories")
        body = {"repository_id": repository["id"], "objective": objective, "limits": LIMITS}
        return self.post("/runs", {**body, **extra})["id"]

    def work(self, model: ScriptedModel | None = None, **options: Any) -> None:
        options.setdefault("verifier", CAPPED)
        worker = RunWorker(self.sessions, model=model, owner_id=self.owner_id, **options)
        assert worker.run_once()
        self.session.expire_all()

    def events(self, run_id: str) -> list[str]:
        output: list[str] = []
        after = 0
        while page := self.get(f"/runs/{run_id}/events?after_sequence={after}"):
            output += [f"{item['event_type']}: {item['summary']}" for item in page]
            after = page[-1]["sequence"]
        return output


@pytest.fixture
def workspace(
    api_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> Workspace:
    return new_workspace(api_client, db_session, monkeypatch)


def new_workspace(
    api_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> Workspace:
    subject = f"swarm-{uuid4()}"
    monkeypatch.setattr(settings, "demo_owner_subject", subject)
    seed_demo_repositories(db_session, owner_subject=subject, repositories=[])
    seed_demo_agents(db_session)
    owner_id = get_active_owner_id(db_session, subject)
    assert owner_id is not None
    return Workspace(api_client, db_session, owner_id)


def test_repair_learns_from_a_failed_test_and_stops_for_a_person(workspace: Workspace) -> None:
    run_id = workspace.repair("Repair retry backoff so no delay exceeds the cap")
    model = ScriptedModel(repair_answers(WRONG_FIX, RIGHT_FIX))
    workspace.work(model)
    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "awaiting_review"
    assert run["report"]["case_id"] == "backoff"
    assert run["report"]["attempts"] == 2
    # The author saw the failure output of attempt one before writing attempt two.
    assert any("50 != 30" in prompt for prompt in model.prompts)
    # Only the retry may vary; every first answer is reproducible.
    assert [item > 0 for item in model.variations] == [False, False, True, False]
    patches = workspace.get(f"/runs/{run_id}/patch-proposals")
    assert len(patches) == 2 and "min(cap" in patches[-1]["diff"]
    tests = workspace.get(f"/runs/{run_id}/tests")
    assert [(item["phase"], item["exit_code"]) for item in tests] == [
        ("baseline", 1),
        ("patched", 1),
        ("baseline", 1),
        ("patched", 0),
    ]
    (review,) = workspace.get(f"/runs/{run_id}/automated-reviews")
    assert review["proposal_id"] == patches[-1]["id"]
    assert {item["kind"] for item in workspace.get(f"/runs/{run_id}/calls")} == {"model", "tool"}
    assert all(
        item["assignments"][0]["selection_reason"]
        for item in workspace.get(f"/runs/{run_id}/tasks")
    )

    decision = {"decision": "approve", "comment": "Checked the diff."}
    workspace.post(f"/runs/{run_id}/review", decision)
    workspace.post(f"/runs/{run_id}/review", decision, status=409)
    assert workspace.get(f"/runs/{run_id}")["status"] == "completed"
    assert workspace.events(run_id)[-1].startswith("swarm.dissolved")


def test_unsolved_repair_escalates_within_its_retry_limit(workspace: Workspace) -> None:
    run_id = workspace.repair("Repair retry backoff", case_id="backoff")
    variants = [WRONG_FIX, *(WRONG_FIX.replace("- 1)", f"- 1) + {n}") for n in range(1, 9))]
    workspace.work(ScriptedModel(repair_answers(*variants)))
    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "needs_investigation"
    assert run["report"]["patch_verified"] is False
    assert len(workspace.get(f"/runs/{run_id}/patch-proposals")) == 4


def test_unapproved_objective_is_inspected_but_never_patched(workspace: Workspace) -> None:
    run_id = workspace.repair("Rewrite the billing system")
    workspace.work()
    assert workspace.get(f"/runs/{run_id}")["status"] == "needs_investigation"
    assert workspace.get(f"/runs/{run_id}/evidence")
    assert not workspace.get(f"/runs/{run_id}/patch-proposals")


def test_source_never_reaches_a_model_without_permission(workspace: Workspace) -> None:
    run_id = workspace.repair("Repair pagination for partial pages")
    model = ScriptedModel(repair_answers(RIGHT_FIX), may_receive_source=False)
    workspace.work(model, verifier=scripted_verifier(lambda diff: True))
    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "awaiting_review"
    assert not model.prompts
    assert "Recorded Fix Library" in {item["agent"] for item in run["report"]["team"]}
    assert any(item.startswith("model.withheld") for item in workspace.events(run_id))


def test_model_outage_falls_back_to_rule_agents(workspace: Workspace) -> None:
    run_id = workspace.repair("Repair pagination for partial pages")
    outage = ModelUnavailable("rate limited")
    names = ("Diagnosis", "ProposedFile", "ReviewAnswer")
    workspace.work(
        ScriptedModel({name: [outage] for name in names}),
        verifier=scripted_verifier(lambda diff: True),
    )
    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "awaiting_review"
    assert {item["mode"] for item in run["report"]["team"]} == {"tool", "rules"}
    assert len(run["report"]["issues"]) == 3


def test_risk_run_records_replacement_decision_and_follow_up(workspace: Workspace) -> None:
    body = {
        "case_id": "synthetic-incident-001",
        "limits": LIMITS,
        "simulate_failure": "risk.incident",
    }
    run_id = workspace.post("/runs/risk", body)["id"]
    workspace.work()
    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "awaiting_review"
    assert run["report"]["contradictions"] and run["report"]["confidence"] == "low"
    trail = workspace.events(run_id)
    assert any("Recruiting a replacement" in item for item in trail)
    assert any("recruitment.granted" in item for item in trail)
    assert "wider outage" not in str(workspace.get(f"/runs/{run_id}/findings"))

    workspace.post(f"/runs/{run_id}/follow-up", status=409)
    comment = "Check whether the missing statements were delivered late."
    workspace.post(f"/runs/{run_id}/review", {"decision": "investigate", "comment": comment})
    follow_up = workspace.post(f"/runs/{run_id}/follow-up")
    assert follow_up["parent_run_id"] == run_id
    assert follow_up["options"] == {"case_id": body["case_id"], "reviewer_note": comment}
    workspace.post(f"/runs/{run_id}/follow-up", status=409)
    workspace.work()
    assert workspace.get(f"/runs/{follow_up['id']}")["status"] == "awaiting_review"


def test_unavailable_agents_are_not_recruited(workspace: Workspace) -> None:
    challengers = workspace.session.scalars(
        select(AgentCardRecord).where(AgentCardRecord.capabilities.contains(["risk.challenge"]))
    ).all()
    assert challengers
    for card in challengers:
        card.availability = "unavailable"
    workspace.session.flush()
    body = {"case_id": "synthetic-policy-001", "limits": LIMITS}
    run_id = workspace.post("/runs/risk", body)["id"]
    workspace.work()
    assert workspace.get(f"/runs/{run_id}")["status"] == "needs_investigation"
    assert any("risk.challenge" in item for item in workspace.events(run_id))


def test_risk_submission_accepts_only_bundled_cases_and_known_failures(
    workspace: Workspace,
) -> None:
    body = {"case_id": "synthetic-policy-001", "limits": LIMITS}
    workspace.post("/runs/risk", {**body, "case_id": "real-case"}, status=404)
    workspace.post("/runs/risk", {**body, "simulate_failure": "risk.analyze"}, status=422)
    workspace.post("/runs/risk", {**body, "evidence": []}, status=422)
    listed = workspace.get("/risk-cases")
    assert len(listed) == 3 and "wider outage" not in str(listed)


def test_time_limit_discards_unfinished_work(workspace: Workspace) -> None:
    run_id = workspace.repair("Repair retry backoff", case_id="backoff")
    ticks = iter(range(0, 10_000, 40))
    clock: Callable[[], float] = lambda: float(next(ticks))  # noqa: E731
    workspace.work(ScriptedModel(repair_answers(RIGHT_FIX)), clock=clock)
    assert workspace.get(f"/runs/{run_id}")["status"] == "failed"
    assert workspace.events(run_id)[-1].startswith("run.timed_out")
    statuses = {item["status"] for item in workspace.get(f"/runs/{run_id}/tasks")}
    assert statuses <= {"completed", "cancelled"}


def test_cancelling_during_work_prevents_further_records(workspace: Workspace) -> None:
    run_id = workspace.repair("Repair retry backoff", case_id="backoff")

    def cancel_then_pass(diff: str) -> bool:
        workspace.post(f"/runs/{run_id}/cancel", status=200)
        return True

    workspace.work(
        ScriptedModel(repair_answers(RIGHT_FIX)), verifier=scripted_verifier(cancel_then_pass)
    )
    assert workspace.get(f"/runs/{run_id}")["status"] == "cancelled"
    assert not workspace.get(f"/runs/{run_id}/tests")
    assert workspace.events(run_id)[-1].startswith("run.cancelled")


@pytest.mark.skipif(os.getenv("AETHERFORGE_DOCKER_CASE") != "1", reason="opt-in Docker sandbox")
def test_real_sandbox_rejects_a_wrong_patch_and_accepts_the_right_one(
    workspace: Workspace,
) -> None:
    run_id = workspace.repair("Repair retry backoff", case_id="backoff")
    workspace.work(ScriptedModel(repair_answers(WRONG_FIX, RIGHT_FIX)), verifier=None)
    assert workspace.get(f"/runs/{run_id}")["status"] == "awaiting_review"
    tests = workspace.get(f"/runs/{run_id}/tests")
    assert [item["exit_code"] for item in tests] == [1, 1, 1, 0]
    assert all(item["image_digest"].startswith("python@sha256:") for item in tests)


@pytest.mark.parametrize(("decision", "moves"), [("approve", 1), ("reject", -1)])
def test_a_persons_decision_changes_the_authors_track_record(
    workspace: Workspace, decision: str, moves: int
) -> None:
    run_id = workspace.repair("Repair retry backoff so no delay exceeds the cap")
    workspace.work(ScriptedModel(repair_answers(RIGHT_FIX)))
    author = workspace.session.scalar(
        select(AgentCardRecord.id).where(AgentCardRecord.name == "Patch Author")
    )
    assert author is not None
    before = completion_rates(workspace.session)[author]

    workspace.post(f"/runs/{run_id}/review", {"decision": decision, "comment": "Checked."})
    workspace.session.expire_all()

    assert (completion_rates(workspace.session)[author] - before) * moves > 0


def test_a_diagnosis_keeps_real_lines_and_a_review_may_report_no_risk(
    workspace: Workspace,
) -> None:
    answers = repair_answers(RIGHT_FIX)
    answers["Diagnosis"] = [
        {**cast(dict[str, Any], answers["Diagnosis"][0]), "faulty_lines": [5, 99]}
    ]
    answers["ReviewAnswer"] = [
        {**cast(dict[str, Any], answers["ReviewAnswer"][0]), "residual_risk": "None"}
    ]
    run_id = workspace.repair("Repair retry backoff so no delay exceeds the cap")
    workspace.work(ScriptedModel(answers))

    findings = {item["agent_name"]: item for item in workspace.get(f"/runs/{run_id}/findings")}
    assert findings["Fault Investigator"]["data"]["faulty_lines"] == [5]
    assert "Independent Reviewer" in findings
