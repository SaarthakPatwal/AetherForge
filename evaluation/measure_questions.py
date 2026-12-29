"""Does a team find the right files better than one agent? Measure it on real bug reports.

Each case is a SWE-bench Lite row: an issue as the question, the commit it was reported
against, and the files the real fix changed. Three methods see the same commit:

* keyword search, with no AI at all
* one agent with the search and read tools
* the swarm

A method scores when a file the real fix changed is its first answer, or among its three.
Nothing from the repository is executed. See docs/EVALUATION.md for how to get the data.
"""

import argparse
import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

from aetherforge_api.model_gateway import build_model
from aetherforge_api.question_agents import (
    RECRUITABLE,
    SoloAgent,
    choose_specialists,
    plan_question,
    question_agents,
)
from aetherforge_api.repo_source import Fetch, RepoSnapshot, best_places, read_archive
from aetherforge_api.settings import settings
from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.swarm.contracts import (
    AgentOutput,
    CallRecord,
    Progress,
    Selection,
    StructuredModel,
    SwarmOutcome,
)
from aetherforge_core.swarm.engine import SwarmEngine
from aetherforge_core.swarm.registry import SwarmRegistry

LIMITS = RunLimits(max_duration_seconds=900, max_retries=3, max_tool_calls=50)
METHODS = ("keyword", "solo", "swarm")


@dataclass
class Tally:
    """An in-memory journal that only counts what the swarm used."""

    model_calls: int = 0
    tokens: int = 0
    failures: list[str] = field(default_factory=list[str])

    def called(self, task: Task, card: AgentCard, record: CallRecord) -> None:
        if record.kind == "model":
            self.model_calls += 1
            self.tokens += record.input_tokens + record.output_tokens

    def failed(self, task: Task, card: AgentCard, reason: str, will_retry: bool) -> None:
        self.failures.append(card.name)

    def plan_recorded(self, plan: TaskPlan) -> None: ...

    def tasks_added(
        self,
        tasks: tuple[Task, ...],
        dependencies: tuple[tuple[UUID, UUID], ...],
        requested_by: str,
        reason: str,
    ) -> None: ...

    def assigned(self, task: Task, selection: Selection) -> None: ...

    def started(self, task: Task, card: AgentCard) -> None: ...

    def completed(self, task: Task, card: AgentCard, output: AgentOutput) -> None: ...

    def event(self, event_type: str, summary: str) -> None: ...

    def skipped(self, task: Task, reason: str) -> None: ...

    def checkpoint(self, progress: Progress) -> None: ...


def git(repository: Path, *arguments: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repository), *arguments], check=True, capture_output=True
    ).stdout


def snapshot_at(repository: Path, name: str, commit: str) -> RepoSnapshot:
    owner, _, project = name.partition("/")
    archive = git(repository, "archive", "--format=zip", "--prefix=repo/", commit)
    return RepoSnapshot(owner, project, commit, read_archive(archive))


def history_from(repository: Path, commit: str) -> Fetch:
    """Serve the History Reader from the local clone instead of GitHub."""

    def fetch(url: str, accept: str, limit: int) -> bytes:
        log = git(repository, "log", "-20", "--format=%H%x09%aI%x09%s", commit).decode()
        rows = [line.split("\t", 2) for line in log.splitlines()]
        return json.dumps(
            [
                {"sha": sha, "commit": {"message": title, "author": {"date": date}}}
                for sha, date, title in rows
            ]
        ).encode()

    return fetch


def gold_files(patch: str) -> list[str]:
    return re.findall(r"^diff --git a/(\S+) b/", patch, re.MULTILINE)


def run_solo(
    snapshot: RepoSnapshot, model: StructuredModel, question: str
) -> tuple[list[str], Tally, SwarmOutcome]:
    objective_id = uuid4()
    task = Task(uuid4(), objective_id, "Solve it alone", "Find the files.", ("repo.solo",))
    tally = Tally()
    engine = SwarmEngine(SwarmRegistry([SoloAgent(snapshot, model)]), tally, LIMITS)
    outcome = engine.run(objective=question, plan=TaskPlan(objective_id, (task,)))
    return answered_files(outcome, "repo.solo"), tally, outcome


def run_swarm(
    snapshot: RepoSnapshot, model: StructuredModel, question: str, fetch: Fetch
) -> tuple[list[str], Tally, SwarmOutcome]:
    tally = Tally()
    specialists = choose_specialists(question, model, tally)
    engine = SwarmEngine(
        SwarmRegistry(question_agents(snapshot, model, fetch)),
        tally,
        LIMITS,
        recruitable=RECRUITABLE,
    )
    outcome = engine.run(objective=question, plan=plan_question(uuid4(), specialists))
    # The coordinator's choice is one more model call, made outside the engine.
    tally.model_calls += 1
    return answered_files(outcome, "repo.diagnose"), tally, outcome


def answered_files(outcome: SwarmOutcome, capability: str) -> list[str]:
    finding = outcome.latest(capability)
    files = finding.finding.data.get("files") if finding else None
    if not isinstance(files, list):
        return []
    return [str(path) for path in cast(list[object], files)][:3]


def score(predicted: list[str], gold: list[str]) -> dict[str, Any]:
    return {
        "files": predicted,
        "first": bool(predicted) and predicted[0] in gold,
        "top3": any(path in gold for path in predicted[:3]),
    }


def summarise(cases: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(cases)
    summary: dict[str, Any] = {"cases": total}
    for method in METHODS:
        results = [case[method] for case in cases]
        summary[method] = {
            "right_file_first": sum(item["first"] for item in results),
            "right_file_in_top3": sum(item["top3"] for item in results),
            "model_calls_per_case": round(sum(i.get("calls", 0) for i in results) / total, 1),
            "tokens_per_case": round(sum(i.get("tokens", 0) for i in results) / total),
            "seconds_per_case": round(sum(i.get("seconds", 0) for i in results) / total, 1),
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", nargs="+", type=Path, required=True, help="SWE-bench JSON")
    parser.add_argument("--repos", type=Path, required=True, help="folder of local clones")
    parser.add_argument("--out", type=Path, default=Path("evaluation/question_report.json"))
    arguments = parser.parse_args()
    model = build_model(settings)
    if model is None or not model.may_receive_source:
        raise SystemExit("Configure a model that may read source code first.")

    rows: list[dict[str, Any]] = []
    for path in arguments.rows:
        data = json.loads(path.read_text(encoding="utf-8"))
        rows += [item.get("row", item) for item in data["rows"]]

    cases: list[dict[str, Any]] = []
    for row in rows:
        repository = arguments.repos / row["repo"].split("/")[1]
        snapshot = snapshot_at(repository, row["repo"], row["base_commit"])
        question = row["problem_statement"][:4000]
        gold = gold_files(row["patch"])
        case: dict[str, Any] = {"id": row["instance_id"], "gold": gold}
        ranked = [path for path, _ in best_places(snapshot.files, question)[:3]]
        case["keyword"] = score(ranked, gold)
        for method in ("solo", "swarm"):
            started = time.monotonic()
            if method == "solo":
                files, tally, outcome = run_solo(snapshot, model, question)
            else:
                fetch = history_from(repository, row["base_commit"])
                files, tally, outcome = run_swarm(snapshot, model, question, fetch)
            case[method] = {
                **score(files, gold),
                "calls": tally.model_calls,
                "tokens": tally.tokens,
                "seconds": round(time.monotonic() - started, 1),
                "status": outcome.status,
                "failed_agents": tally.failures,
            }
        cases.append(case)
        print(
            case["id"],
            " ".join(f"{m}={'top1' if case[m]['first'] else case[m]['top3']}" for m in METHODS),
            flush=True,
        )
        # Written after every case, so an interrupted run keeps what it measured.
        report = {"model": model.model_id, "summary": summarise(cases), "cases": cases}
        arguments.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summarise(cases), indent=2))


if __name__ == "__main__":
    main()
