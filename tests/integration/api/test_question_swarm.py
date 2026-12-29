"""A question about a repository, from submission to a person's decision."""

from typing import Any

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
    workspace.work(ScriptedModel(answers("concern", "pass")), fetch=repository_fetch(FILES))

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
    workspace.post(f"/runs/{run_id}/review", {"decision": "approve", "comment": "Right file."})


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
