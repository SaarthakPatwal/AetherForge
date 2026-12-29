"""A run survives the sudden end of its worker at any point, without repeating work."""

from collections import Counter
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from aetherforge_api.database import engine
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.main import app
from aetherforge_api.models import RunRecord
from aetherforge_api.run_journal import PostgresJournal
from aetherforge_api.runtime_limits import MAX_RESUMES, STALE_SECONDS, beat
from aetherforge_api.worker import RunWorker
from aetherforge_core.swarm.contracts import ModelReply, ModelUnavailable, SwarmStopped
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.orm import Session

from tests.integration.api.test_own_agents import ask, described, report
from tests.integration.api.test_question_swarm import FILES, answers, submit
from tests.integration.api.test_swarm_worker import LIMITS, Workspace, new_workspace, workspace
from tests.support import (
    RIGHT_FIX,
    WRONG_FIX,
    Answer,
    ScriptedModel,
    repair_answers,
    repository_fetch,
    scripted_verifier,
)

__all__ = ["workspace"]


class PowerCut(BaseException):
    """Ends the worker without letting it clean up, unlike any ordinary error."""


class PromptedModel:
    """Answers from the prompt alone, so a repeated call gets the same answer."""

    model_id = "test/prompted"
    is_local = True
    may_receive_source = True

    def complete[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], max_tokens: int, variation: int = 0
    ) -> ModelReply[T]:
        scripted: dict[str, list[Answer]] = {
            **answers("concern" if "corrected" not in user else "pass"),
            **repair_answers(RIGHT_FIX if "50 != 30" in user else WRONG_FIX),
        }
        if "Broken One" in system:
            raise ModelUnavailable("Always down.")
        scripted["OwnReport"] = report("Nothing found.")
        if schema.__name__ == "SearchTurn":
            step = 0 if "(nothing)" in user else 1 if "> read" not in user else 2
            scripted["SearchTurn"] = [scripted["SearchTurn"][step]]
        if schema.__name__ == "DiagnosisReport" and "Your earlier answer was" in user:
            scripted["DiagnosisReport"][0]["arguments"]["cause"] = "A corrected cause."  # type: ignore[index]
        return ScriptedModel(scripted).complete(
            system=system, user=user, schema=schema, max_tokens=max_tokens, variation=variation
        )


class CutAfter:
    """Cuts the power once, right after the given database write."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, write: int) -> None:
        self.left = write
        self.writes = 0
        original = PostgresJournal._active_run  # pyright: ignore[reportPrivateUsage]
        cut = self

        @contextmanager
        def counted(journal: PostgresJournal) -> Generator[tuple[Session, RunRecord]]:
            with original(journal) as held:
                yield held
            cut.writes += 1
            cut.left -= 1
            if cut.left == 0:
                raise PowerCut

        monkeypatch.setattr(PostgresJournal, "_active_run", counted)


@contextmanager
def fresh_workspace(monkeypatch: pytest.MonkeyPatch) -> Generator[Workspace]:
    """One rolled-back transaction per case; a single long one gets slower and slower."""
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        monkeypatch.setitem(app.dependency_overrides, get_db_session, lambda: session)
        try:
            yield new_workspace(TestClient(app), session, monkeypatch)
        finally:
            session.close()
            transaction.rollback()


def worker(space: Workspace, **options: Any) -> RunWorker:
    options.setdefault("model", PromptedModel())
    options.setdefault("verifier", scripted_verifier(lambda diff: "min(cap" in diff))
    options.setdefault("fetch", repository_fetch(FILES))
    return RunWorker(space.sessions, owner_id=space.owner_id, **options)


def record(space: Workspace, run_id: str) -> RunRecord:
    space.session.expire_all()
    found = space.session.get(RunRecord, UUID(run_id))
    assert found is not None
    return found


def go_silent(space: Workspace, run_id: str) -> None:
    """Let enough time pass for others to notice that the worker is gone."""
    run = record(space, run_id)
    assert run.worker_seen_at is not None and run.worker_deadline_at is not None
    long_ago = timedelta(seconds=STALE_SECONDS + 5)
    run.worker_seen_at -= long_ago
    run.worker_deadline_at -= long_ago
    space.session.flush()


def start(space: Workspace, workflow: str) -> str:
    if workflow == "question":
        return submit(space)
    if workflow == "own agents":
        own = {item["name"]: item["id"] for item in space.get("/own-agents")}
        for name in sorted({"Reader One", "Broken One"} - own.keys()):
            own[name] = space.post("/own-agents", described(name, may_search=True))["id"]
        return ask(space, own["Reader One"], own["Broken One"])["id"]
    if workflow == "repair":
        return space.repair("Repair retry backoff", case_id="backoff")
    body = {
        "case_id": "synthetic-incident-001",
        "limits": LIMITS,
        "simulate_failure": "risk.incident",
    }
    return space.post("/runs/risk", body)["id"]


def result(space: Workspace, run_id: str) -> dict[str, Any]:
    """What a person sees at the end, without IDs and times."""
    run = space.get(f"/runs/{run_id}")
    findings = space.get(f"/runs/{run_id}/findings")
    tasks = space.get(f"/runs/{run_id}/tasks")
    report = {k: v for k, v in run["report"].items() if k != "cited_evidence"}
    for member in report["team"]:
        # An own agent's capability contains its random ID.
        member["capability"] = member["capability"].split(".")[0]
    return {
        "status": run["status"],
        "report": report,
        "findings": [(item["agent_name"], item["kind"]) for item in findings],
        "tasks": Counter((item["title"], item["status"]) for item in tasks),
        "patches": len(space.get(f"/runs/{run_id}/patch-proposals")),
        "tests": [
            (item["phase"], item["exit_code"]) for item in space.get(f"/runs/{run_id}/tests")
        ],
    }


@pytest.mark.parametrize("workflow", ["question", "own agents", "repair", "risk"])
def test_a_power_cut_after_any_write_changes_nothing_in_the_result(
    monkeypatch: pytest.MonkeyPatch, workflow: str
) -> None:
    options: dict[str, Any] = {"model": None} if workflow == "risk" else {}
    with pytest.MonkeyPatch.context() as patch:
        counter = CutAfter(patch, 0)
        with fresh_workspace(monkeypatch) as workspace:
            whole = start(workspace, workflow)
            assert worker(workspace, **options).run_once()
            expected = result(workspace, whole)
    assert expected["status"] == "awaiting_review" and counter.writes > 20

    for write in range(1, counter.writes):
        with fresh_workspace(monkeypatch) as workspace:
            with pytest.MonkeyPatch.context() as patch:
                CutAfter(patch, write)
                run_id = start(workspace, workflow)
                with pytest.raises(PowerCut):
                    worker(workspace, **options).run_once()
            # Nobody may take the run while its worker could still be alive.
            assert not worker(workspace, **options).run_once()
            go_silent(workspace, run_id)
            assert worker(workspace, **options).run_once()
            assert result(workspace, run_id) == expected, f"after write {write}"
            events = workspace.events(run_id)
            assert sum(item.startswith("run.resumed") for item in events) == 1


def test_a_worker_that_wakes_up_late_cannot_write_to_a_run_it_lost(workspace: Workspace) -> None:
    run_id = start(workspace, "question")
    with pytest.MonkeyPatch.context() as patch:
        CutAfter(patch, 12)
        with pytest.raises(PowerCut):
            worker(workspace).run_once()
    old_token = record(workspace, run_id).worker_token
    assert old_token is not None and beat(workspace.session, run_id=UUID(run_id), token=old_token)
    go_silent(workspace, run_id)

    assert worker(workspace).run_once()
    assert not beat(workspace.session, run_id=UUID(run_id), token=old_token)
    sleeper = PostgresJournal(
        workspace.sessions,
        owner_id=workspace.owner_id,
        run_id=UUID(run_id),
        worker_token=old_token,
    )
    record(workspace, run_id).status = "executing"
    workspace.session.flush()
    with pytest.raises(SwarmStopped, match="Another worker"):
        sleeper.event("late", "Too late.")


def test_ctrl_c_hands_the_run_over_at_once(workspace: Workspace) -> None:
    run_id = start(workspace, "repair")

    def interrupted(diff: str) -> bool:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        worker(workspace, verifier=scripted_verifier(interrupted)).run_once()
    assert worker(workspace).run_once()
    assert workspace.get(f"/runs/{run_id}")["status"] == "awaiting_review"


def test_only_working_time_counts_against_the_time_limit(workspace: Workspace) -> None:
    run_id = start(workspace, "question")
    with pytest.MonkeyPatch.context() as patch:
        CutAfter(patch, 12)
        with pytest.raises(PowerCut):
            worker(workspace).run_once()
    run = record(workspace, run_id)
    # The laptop was off for a day, long past the original deadline.
    yesterday = datetime.now(UTC) - timedelta(days=1)
    run.worker_seen_at = yesterday
    run.worker_deadline_at = yesterday + timedelta(seconds=120)
    workspace.session.flush()
    assert worker(workspace).run_once()
    workspace.session.expire_all()
    assert workspace.get(f"/runs/{run_id}")["status"] == "awaiting_review"


def test_a_run_that_keeps_breaking_its_worker_is_closed(workspace: Workspace) -> None:
    run_id = start(workspace, "question")
    for _ in range(MAX_RESUMES + 1):
        with pytest.MonkeyPatch.context() as patch:
            CutAfter(patch, 1)
            with pytest.raises(PowerCut):
                worker(workspace).run_once()
        go_silent(workspace, run_id)
    assert worker(workspace).run_once()
    assert workspace.get(f"/runs/{run_id}")["status"] == "failed"
    assert "interrupted more than" in workspace.events(run_id)[-1]
