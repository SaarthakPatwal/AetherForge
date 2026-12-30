"""A question about a repository, from submission to a person's decision."""

from typing import Any, cast

import pytest
from aetherforge_api.repo_source import RepositoryError
from aetherforge_core.swarm.contracts import ModelUnavailable

from tests.integration.api.test_swarm_worker import LIMITS, Workspace, workspace
from tests.support import Answer, ScriptedModel, repository_fetch

__all__ = ["workspace"]

FILES = {
    "shop/cart.py": "def cart_total(items):\n    return sum(items[1:])\n",
    "tests/test_cart.py": "from shop.cart import cart_total\nassert cart_total([2, 3]) == 5\n",
}
QUESTION = "Why is cart_total wrong since the recent change?"


def tool(name: str, **arguments: Any) -> Answer:
    return {"tool": name, "arguments": arguments}


def answers(*verdicts: str) -> dict[str, list[Answer]]:
    return {
        "TeamChoice": [tool("choose", specialists=["history", "tests", "nonsense"], reason="r")],
        "SearchTurn": [
            tool("search", text="cart_total"),
            tool("read", path="shop/cart.py", start_line=1),
            tool("done", summary="The total is computed in shop/cart.py."),
        ],
        "HistoryReport": [tool("report", summary="A recent commit changed the total.")],
        "DiagnosisReport": [
            tool(
                "report",
                code_says="The loop that calls this is not shown.",
                cause="The slice skips the first item.",
                files=["shop/cart.py", "made/up.py"],
                suggested_change="return sum(items)",
                evidence_ids=["E-not-real"],
                confidence="high",
                look_for="",
            )
        ],
        "ChallengeReport": [
            tool("report", verdict=verdict, summary=f"Verdict {verdict} after reading.")
            for verdict in verdicts
        ],
    }


def submit(space: Workspace) -> str:
    body = {
        "repository_url": "https://github.com/someone/shop",
        "question": QUESTION,
        "limits": {**LIMITS, "max_tool_calls": 50},
    }
    return space.post("/runs/question", body)["id"]


def test_a_team_is_chosen_from_the_question_and_answers_with_files(workspace: Workspace) -> None:
    run_id = submit(workspace)
    model = ScriptedModel(answers("concern", "pass"))
    workspace.work(model, fetch=repository_fetch(FILES))

    run = workspace.get(f"/runs/{run_id}")
    report = run["report"]
    assert run["status"] == "awaiting_review" and run["base_revision"] == "a" * 40
    assert report["files"] == ["shop/cart.py"] and report["verified"] is False
    # An invented citation is dropped, so the answer is marked as unsupported.
    assert report["confidence"] == "low"
    team = {member["agent"] for member in report["team"]}
    assert {"Code Searcher", "History Reader", "Test Finder", "Investigator", "Challenger"} <= team
    assert "Security Reviewer" not in team
    findings = workspace.get(f"/runs/{run_id}/findings")
    # The concern sent the answer back once.
    assert sum(item["agent_name"] == "Investigator" for item in findings) == 2
    assert report["verdict"] == "pass"
    # The challenger is told when the investigator admits that it did not see the code.
    assert any("Answer: " in text and "is not shown" in text for text in model.prompts)
    workspace.post(f"/runs/{run_id}/review", {"decision": "approve", "comment": "Right file."})


def test_code_already_read_survives_a_reply_that_is_not_a_tool_call(workspace: Workspace) -> None:
    run_id = submit(workspace)
    script = answers("pass")
    script["SearchTurn"] = [*script["SearchTurn"][:2], ModelUnavailable("Prose, not a tool.")]
    workspace.work(ScriptedModel(script), fetch=repository_fetch(FILES))

    report = workspace.get(f"/runs/{run_id}")["report"]
    team = {member["agent"] for member in report["team"]}
    assert "Code Searcher" in team and "Keyword Searcher" not in team
    assert report["issues"] == [] and report["files"] == ["shop/cart.py"]
    # The refused reply is still on record.
    calls = workspace.get(f"/runs/{run_id}/calls")
    assert any(call["kind"] == "model" and not call["succeeded"] for call in calls)


def test_a_file_named_from_memory_is_opened_before_the_answer_counts(
    workspace: Workspace,
) -> None:
    files = {**FILES, "shop/prices.py": "x = 0\n", "shop/far.py": "y = 0\n"}
    script = answers("pass")
    script["SearchTurn"] = [
        tool("read", path="shop/cart.py", start_line=1),
        tool("done", summary="Read the cart."),
    ]
    report = cast(dict[str, Any], script["DiagnosisReport"][0])["arguments"]
    report["files"] = ["shop/prices.py"]
    run_id = submit(workspace)
    workspace.work(ScriptedModel(script), fetch=repository_fetch(files))

    evidence = workspace.get(f"/runs/{run_id}/evidence")
    assert any(item["source_ref"].startswith("shop/prices.py:") for item in evidence)
    reasons = workspace.get(f"/runs/{run_id}")["report"]["confidence_reasons"]
    assert not any("did not read" in reason for reason in reasons)

    # Still unread at the end, so nobody can call the answer proven.
    script["DiagnosisReport"] = [
        tool("report", **{**report, "files": ["shop/cart.py"], "look_for": "the caller"}),
        tool("report", **{**report, "files": ["shop/far.py"]}),
    ]
    run_id = submit(workspace)
    workspace.work(ScriptedModel(script), fetch=repository_fetch(files))
    final = workspace.get(f"/runs/{run_id}")["report"]
    assert final["confidence"] == "low"
    assert "the answer names a file the team did not read" in final["confidence_reasons"]


def test_rule_agents_still_find_the_file_without_a_model(workspace: Workspace) -> None:
    run_id = submit(workspace)
    workspace.work(None, fetch=repository_fetch(FILES))

    report = workspace.get(f"/runs/{run_id}")["report"]
    assert report["files"][0] == "shop/cart.py"
    assert report["confidence"] == "low" and "no model" in " ".join(report["confidence_reasons"])


def test_an_unreadable_repository_and_a_bad_link_are_reported(workspace: Workspace) -> None:
    body = {"repository_url": "https://evil.example/a/b", "question": QUESTION, "limits": LIMITS}
    workspace.post("/runs/question", body, status=422)

    run_id = submit(workspace)
    workspace.work(None, fetch=repository_fetch({"README.md": "nothing"}))
    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "needs_investigation" and "Python" in run["report"]["issues"][0]


def test_hosted_models_without_permission_never_see_the_code(workspace: Workspace) -> None:
    submit(workspace)
    model = ScriptedModel(answers("pass"), may_receive_source=False)
    workspace.work(model, fetch=repository_fetch(FILES))
    assert model.prompts == []


@pytest.mark.parametrize("broken", ["github", "model"])
def test_missing_history_does_not_stop_the_answer(workspace: Workspace, broken: str) -> None:
    working = repository_fetch(FILES)

    def fetch(url: str, accept: str, limit: int) -> bytes:
        if broken == "github" and "/commits?" in url:
            raise RepositoryError("GitHub's request limit was reached. Try again later.")
        return working(url, accept, limit)

    script = answers("pass")
    if broken == "model":
        script["HistoryReport"] = [ModelUnavailable("Prose, not a tool.")]
    run_id = submit(workspace)
    workspace.work(ScriptedModel(script), fetch=fetch)

    run = workspace.get(f"/runs/{run_id}")
    assert run["status"] == "awaiting_review" and run["report"]["files"] == ["shop/cart.py"]
    (history,) = [
        item for item in workspace.get(f"/runs/{run_id}/findings") if item["kind"] == "history"
    ]
    assert ("limit was reached" if broken == "github" else "Listed the latest") in history[
        "summary"
    ]


def test_a_second_search_does_not_deny_what_the_first_one_found(workspace: Workspace) -> None:
    script = answers("pass")
    del script["SearchTurn"]
    first = cast(dict[str, Any], script["DiagnosisReport"][0])["arguments"]
    script["DiagnosisReport"].insert(0, tool("report", **{**first, "look_for": "the caller"}))
    run_id = submit(workspace)
    workspace.work(ScriptedModel(script), fetch=repository_fetch(FILES))

    summaries = [
        item["summary"]
        for item in workspace.get(f"/runs/{run_id}/findings")
        if item["kind"] == "search"
    ]
    assert len(summaries) == 2 and "already read shop/cart.py" in summaries[1]


def test_a_used_up_limit_is_reported_only_for_its_own_run(workspace: Workspace) -> None:
    class LimitedModel(ScriptedModel):
        rate_limited = True

    model = LimitedModel(answers("pass"))
    run_id = submit(workspace)
    workspace.work(model, fetch=repository_fetch(FILES))
    assert workspace.get(f"/runs/{run_id}")["report"]["issues"] == []
