"""Agents that people create: who may see them, and how they join a team."""

from typing import Any
from uuid import uuid4

import pytest
from aetherforge_api.own_agents import MAX_OWN_AGENTS
from aetherforge_api.settings import settings
from aetherforge_core.swarm.contracts import ModelUnavailable
from fastapi.testclient import TestClient
from pydantic import SecretStr

from tests.integration.api.test_accounts import new_name, sign_up
from tests.integration.api.test_question_swarm import FILES, QUESTION, answers, tool
from tests.integration.api.test_swarm_worker import LIMITS, Workspace, workspace
from tests.support import Answer, ScriptedModel, repository_fetch

__all__ = ["workspace"]


def described(name: str = "Rounding Checker", **changes: Any) -> dict[str, Any]:
    body = {
        "name": name,
        "description": "Looks for rounding mistakes",
        "instructions": "Look for sums of money that lose cents, and name the exact line.",
        "may_search": False,
    }
    return {**body, **changes}


def report(summary: str) -> list[Answer]:
    return [tool("report", summary=summary, evidence_ids=["E-invented"], confidence="moderate")]


def ask(space: Workspace, *agents: str, status: int = 201) -> Any:
    body = {
        "repository_url": "https://github.com/someone/shop",
        "question": QUESTION,
        "limits": {**LIMITS, "max_tool_calls": 50},
        "agent_ids": list(agents),
    }
    return space.post("/runs/question", body, status)


def test_an_own_agent_reports_to_the_team_before_the_answer(workspace: Workspace) -> None:
    agent = workspace.post("/own-agents", described())
    run_id = ask(workspace, agent["id"])["id"]
    model = ScriptedModel({**answers("pass"), "OwnReport": report("Cents are lost on line 2.")})
    workspace.work(model, fetch=repository_fetch(FILES))

    assert workspace.get(f"/runs/{run_id}")["status"] == "awaiting_review"
    tasks = {item["title"]: item for item in workspace.get(f"/runs/{run_id}/tasks")}
    own = tasks["Rounding Checker"]
    assert own["status"] == "completed" and own["optional"]
    assert own["dependencies"] == [tasks["Find the relevant code"]["id"]]
    assert own["id"] in tasks["Explain the cause"]["dependencies"]
    # The investigator read the report, and the invented citation was dropped.
    assert any("Rounding Checker: Cents are lost" in prompt for prompt in model.prompts)
    findings = workspace.get(f"/runs/{run_id}/findings")
    (finding,) = [item for item in findings if item["agent_name"] == "Rounding Checker"]
    assert finding["citations"] == []


def test_only_an_agent_with_permission_reads_more_code(workspace: Workspace) -> None:
    quiet = workspace.post("/own-agents", described("Quiet One"))["id"]
    reader = workspace.post("/own-agents", described("Reader One", may_search=True))["id"]
    run_id = ask(workspace, quiet, reader)["id"]
    model = ScriptedModel({**answers("pass"), "OwnReport": report("Nothing found.")})
    workspace.work(model, fetch=repository_fetch(FILES))
    tools = {
        item["agent_name"]
        for item in workspace.get(f"/runs/{run_id}/calls")
        if item["kind"] == "tool"
    }
    assert "Reader One" in tools and "Quiet One" not in tools


def test_a_failing_or_removed_agent_does_not_stop_the_team(workspace: Workspace) -> None:
    broken = workspace.post("/own-agents", described("Broken One"))["id"]
    removed = workspace.post("/own-agents", described("Removed One"))["id"]
    run_id = ask(workspace, broken, removed)["id"]
    assert workspace.client.delete(f"/api/v1/own-agents/{removed}").status_code == 204
    model = ScriptedModel({**answers("pass"), "OwnReport": [ModelUnavailable("Down.")]})
    workspace.work(model, fetch=repository_fetch(FILES))

    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "awaiting_review" and run["report"]["cause"]
    assert "optional step 'Broken One' was skipped" in " ".join(run["report"]["issues"])
    assert "no longer exists" in " ".join(workspace.events(run_id))


def test_own_agents_rest_without_a_model(workspace: Workspace) -> None:
    agent = workspace.post("/own-agents", described())["id"]
    run_id = ask(workspace, agent)["id"]
    workspace.work(None, fetch=repository_fetch(FILES))
    assert workspace.get(f"/runs/{run_id}")["status"] == "awaiting_review"
    assert "need an AI model" in " ".join(workspace.events(run_id))


def test_a_follow_up_keeps_the_same_own_agents(workspace: Workspace) -> None:
    agent = workspace.post("/own-agents", described())["id"]
    run_id = ask(workspace, agent)["id"]
    scripted = {**answers("pass"), "OwnReport": report("Nothing found.")}
    workspace.work(ScriptedModel(scripted), fetch=repository_fetch(FILES))
    workspace.post(f"/runs/{run_id}/review", {"decision": "investigate", "comment": "Look again."})
    follow_up = workspace.post(f"/runs/{run_id}/follow-up")["id"]
    workspace.work(ScriptedModel(scripted), fetch=repository_fetch(FILES))
    titles = {item["title"] for item in workspace.get(f"/runs/{follow_up}/tasks")}
    assert "Rounding Checker" in titles


def test_changing_an_agent_makes_a_new_version(workspace: Workspace) -> None:
    first = workspace.post("/own-agents", described())
    path = f"/api/v1/own-agents/{first['id']}"
    second = workspace.client.put(path, json=described(description="A better line")).json()
    assert second["version"] == "2.0.0" and second["id"] != first["id"]
    assert [item["id"] for item in workspace.get("/own-agents")] == [second["id"]]
    # The old version is out of use, so it can be neither changed, removed, nor asked.
    assert workspace.client.put(path, json=described()).status_code == 404
    assert workspace.client.delete(path).status_code == 404
    ask(workspace, first["id"], status=404)


def test_names_and_numbers_are_limited(workspace: Workspace) -> None:
    workspace.post("/own-agents", described("investigator"), status=409)
    workspace.post("/own-agents", described("  Checker 0  "))
    workspace.post("/own-agents", described("CHECKER 0"), status=409)
    for bad in ({"name": "ab"}, {"name": "two\nlines"}, {"instructions": "short"}, {"owner": "x"}):
        workspace.post("/own-agents", described(**{"name": "Checker X", **bad}), status=422)
    for number in range(1, MAX_OWN_AGENTS):
        workspace.post("/own-agents", described(f"Checker {number}"))
    workspace.post("/own-agents", described("One too many"), status=409)
    chosen = [item["id"] for item in workspace.get("/own-agents")][:4]
    ask(workspace, *chosen, status=422)
    ask(workspace, str(uuid4()), status=404)


def test_nobody_sees_or_uses_somebody_elses_agent(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "auth_mode", "accounts")
    monkeypatch.setattr(settings, "session_secret", SecretStr("s" * 40))
    monkeypatch.setattr(settings, "signup_code", SecretStr("let-me-in"))
    assert api_client.get("/api/v1/own-agents").status_code == 401
    assert sign_up(api_client, new_name()).status_code == 201
    agent = api_client.post("/api/v1/own-agents", json=described()).json()
    assert api_client.get(f"/api/v1/agents/{agent['id']}").status_code == 200

    api_client.cookies.clear()
    assert sign_up(api_client, new_name()).status_code == 201
    assert api_client.get("/api/v1/own-agents").json() == []
    assert agent["id"] not in {item["id"] for item in api_client.get("/api/v1/agents").json()}
    capability = f"own.{agent['id'].replace('-', '')[:12]}"
    listed = api_client.get("/api/v1/agents", params={"capability": capability})
    assert listed.json() == []
    path = f"/api/v1/own-agents/{agent['id']}"
    assert api_client.get(f"/api/v1/agents/{agent['id']}").status_code == 404
    assert api_client.put(path, json=described()).status_code == 404
    assert api_client.delete(path).status_code == 404
    body = {
        "repository_url": "https://github.com/someone/shop",
        "question": QUESTION,
        "limits": LIMITS,
        "agent_ids": [agent["id"]],
    }
    assert api_client.post("/api/v1/runs/question", json=body).status_code == 404
    # Two people may use the same name.
    assert api_client.post("/api/v1/own-agents", json=described()).status_code == 201
