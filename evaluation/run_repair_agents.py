"""Measure how many approved cases the configured model repairs by itself.

The recorded-fix backup is excluded, so a pass means the model wrote the patch and the
held-out checks passed in the sandbox. Run from the repository root with Docker running:

    uv run python -m evaluation.run_repair_agents --output evaluation/repair_agent_report.json
"""

import argparse
import json
import time
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

from aetherforge_api.model_gateway import build_model
from aetherforge_api.repair_agents import (
    RECRUITABLE,
    RecordedFixAuthor,
    RepairWorkspace,
    local_verifier,
    plan_repair,
    repair_agents,
)
from aetherforge_api.repository_inspection import BUNDLED_REPOSITORY_ID, BundledRepositoryReader
from aetherforge_api.settings import settings
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.repair.cases import RepairCase, load_repair_cases
from aetherforge_core.swarm.contracts import StructuredModel
from aetherforge_core.swarm.engine import SwarmEngine
from aetherforge_core.swarm.memory_journal import MemoryJournal
from aetherforge_core.swarm.registry import SwarmRegistry

ROOT = Path(__file__).resolve().parent.parent
LIMITS = RunLimits(max_duration_seconds=300, max_retries=3, max_tool_calls=30)

# Written before the measurement and not tuned afterwards. The second backoff wording had
# already failed once in a live run, and it stays here for that reason.
WORDINGS = {
    "pagination": (
        "The page count is wrong when the items do not divide evenly",
        "Some items at the end of the list never show up on any page",
    ),
    "parser": (
        "The count parser fails on an input of only spaces",
        "Blank text should be read as zero by the count parser",
    ),
    "intervals": (
        "Merged ranges sometimes end too early",
        "Fix interval merging when one interval sits inside another",
    ),
    "backoff": (
        "Retries wait too long, starting with the first one",
        "Fix the retry delay so that it never goes above the configured cap",
    ),
}


def run_case(
    case: RepairCase, objective: str, cases: tuple[RepairCase, ...], model: StructuredModel
) -> dict[str, object]:
    """Run one full swarm and summarize what actually happened."""
    reader = BundledRepositoryReader(ROOT, cases)
    workspace = RepairWorkspace(
        ROOT,
        case,
        lambda: reader.inspect(
            provider_repo_id=BUNDLED_REPOSITORY_ID, ref="bundled", objective=objective
        ),
        local_verifier(ROOT),
    )
    agents = [
        agent
        for agent in repair_agents(workspace, model)
        if not isinstance(agent, RecordedFixAuthor)
    ]
    journal = MemoryJournal()
    started = time.monotonic()
    outcome = SwarmEngine(SwarmRegistry(agents), journal, LIMITS, recruitable=RECRUITABLE).run(
        objective=objective, plan=plan_repair(uuid4(), objective, case)
    )
    tests = [item for item in outcome.findings if item.capability == "python.test"]
    review = outcome.latest("python.review")
    calls = [call for call in journal.calls if call.kind == "model"]
    return {
        "case_id": case.id,
        "objective": objective,
        "verified": bool(tests) and tests[-1].finding.data["verified"] is True,
        "attempts": len(tests),
        "status": outcome.status,
        "advisory_verdict": review.finding.data["verdict"] if review else None,
        "model_calls": len(calls),
        "rejected_model_answers": sum(not call.succeeded for call in calls),
        "input_tokens": sum(call.input_tokens for call in calls),
        "output_tokens": sum(call.output_tokens for call in calls),
        "seconds": round(time.monotonic() - started, 1),
        "issues": list(outcome.issues),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--heldout", action="store_true", help="Use the bugs that never guided development"
    )
    args = parser.parse_args(argv)
    model = build_model(settings)
    if model is None or not model.may_receive_source:
        parser.error("Configure a model that may receive source, for example a local Ollama model.")
    catalog = "evaluation/heldout/cases.json" if args.heldout else "evaluation/repair_cases.json"
    cases = load_repair_cases(ROOT, catalog)
    results = [
        run_case(case, objective, cases, model)
        for case in cases
        for objective in (case.objective, *WORDINGS.get(case.id, ()))
    ]
    report = {
        "scope": "heldout_cases" if args.heldout else "development_cases_three_wordings",
        "model": model.model_id,
        "verified_count": sum(item["verified"] is True for item in results),
        "run_count": len(results),
        "runs": results,
    }
    encoded = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
