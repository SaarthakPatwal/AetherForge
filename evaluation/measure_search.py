"""Does search by meaning find the right file more often than search by words?

Two sets: real bug reports from SWE-bench Lite, which often name the code, and questions
in plain words (``plain_questions.json``), written before any result was seen. Needs the
two local clones and ``AETHERFORGE_EMBEDDING_MODEL``. With ``--agent`` the configured
model also searches by itself, once with each kind of search.
"""

import argparse
import json
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from aetherforge_api.meaning import MeaningSearch, OllamaEmbedder, Search, VectorCache, WordSearch
from aetherforge_api.model_gateway import build_model
from aetherforge_api.question_agents import CodeSearcher
from aetherforge_api.repo_source import RepoSnapshot
from aetherforge_api.settings import settings
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.swarm.contracts import StructuredModel
from aetherforge_core.swarm.engine import SwarmEngine
from aetherforge_core.swarm.registry import SwarmRegistry

from evaluation.measure_questions import LIMITS, Tally, gold_files, snapshot_at

QUESTIONS = Path(__file__).parent / "plain_questions.json"
type Case = tuple[str, str, str, str, list[str]]


class MemoryCache(VectorCache):
    """Keeps vectors for this measurement only, so it needs no database."""

    def __init__(self) -> None:
        self._known: dict[str, Any] = {}

    def get(self, model: str, hashes: list[str]) -> dict[str, Any]:
        return {key: self._known[key] for key in hashes if key in self._known}

    def put(self, model: str, vectors: dict[str, Any]) -> None:
        self._known.update(vectors)


def rank_of(paths: list[str], gold: list[str]) -> int | None:
    return next((rank for rank, path in enumerate(paths, 1) if path in gold), None)


def files_read(
    snapshot: RepoSnapshot, model: StructuredModel, question: str, search: Search
) -> list[str]:
    """The files a searching agent chose to read, in order."""
    objective_id = uuid4()
    task = Task(uuid4(), objective_id, "Find the code", "Search and read.", ("repo.search",))
    engine = SwarmEngine(SwarmRegistry([CodeSearcher(snapshot, model, search)]), Tally(), LIMITS)
    outcome = engine.run(objective=question, plan=TaskPlan(objective_id, (task,)))
    return list(dict.fromkeys(item.source.rsplit(":", 1)[0] for item in outcome.evidence))


def load_cases(rows: list[Path]) -> list[Case]:
    cases: list[Case] = [
        ("plain words", item["repo"], item["commit"], item["question"], item["files"])
        for item in json.loads(QUESTIONS.read_text(encoding="utf-8"))
    ]
    for path in rows:
        for item in json.loads(path.read_text(encoding="utf-8"))["rows"]:
            row = item.get("row", item)
            question = row["problem_statement"][:4000]
            gold = gold_files(row["patch"])
            cases.append(("bug reports", row["repo"], row["base_commit"], question, gold))
    return cases


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for kind in dict.fromkeys(item["set"] for item in results):
        chosen = [item for item in results if item["set"] == kind]
        summary[kind] = {"cases": len(chosen)}
        for method in chosen[0]["rank"]:
            ranks = [item["rank"][method] or 99 for item in chosen]
            summary[kind][method] = {
                "first": sum(rank == 1 for rank in ranks),
                "top3": sum(rank <= 3 for rank in ranks),
                "top6": sum(rank <= 6 for rank in ranks),
            }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", nargs="*", type=Path, default=[], help="SWE-bench JSON")
    parser.add_argument("--repos", type=Path, required=True, help="folder of local clones")
    parser.add_argument("--agent", action="store_true", help="let the model search as well")
    parser.add_argument("--out", type=Path, default=Path("evaluation/search_report.json"))
    arguments = parser.parse_args()
    if not settings.embedding_model:
        raise SystemExit("Set AETHERFORGE_EMBEDDING_MODEL first.")
    embedder = OllamaEmbedder(settings.ollama_url, settings.embedding_model)
    model = build_model(settings) if arguments.agent else None
    if arguments.agent and (model is None or not model.may_receive_source):
        raise SystemExit("Configure a model that may read source code first.")

    cache = MemoryCache()
    results: list[dict[str, Any]] = []
    for kind, repo, commit, question, gold in load_cases(arguments.rows):
        snapshot = snapshot_at(arguments.repos / repo.split("/")[1], repo, commit)
        words, both = WordSearch(snapshot.files), MeaningSearch(snapshot.files, embedder, cache)
        started = time.monotonic()
        ranked = {"words": words.places(question), "words and meaning": both.places(question)}
        rank = {
            name: rank_of([path for path, _ in places], gold) for name, places in ranked.items()
        }
        if model is not None:
            for name, search in (("words", words), ("words and meaning", both)):
                read = files_read(snapshot, model, question, search)
                rank[f"agent with {name}"] = rank_of(read, gold)
        seconds = round(time.monotonic() - started, 1)
        results.append(
            {"set": kind, "question": question[:90], "gold": gold, "rank": rank, "seconds": seconds}
        )
        print(f"{seconds:6.1f}s {list(rank.values())} {question[:60]!r}", flush=True)
        # Written after every case, so an interrupted run keeps what it measured.
        report = {
            "embedding_model": settings.embedding_model,
            "agent_model": model.model_id if model else None,
            "summary": summarise(results),
            "cases": results,
        }
        arguments.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summarise(results), indent=1))


if __name__ == "__main__":
    main()
