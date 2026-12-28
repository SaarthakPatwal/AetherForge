"""Replay the bundled fictional investigations with rule- and tool-backed agents."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from aetherforge_core.risk.catalog import load_cases
from aetherforge_core.risk.routing import KeywordRouter
from aetherforge_core.risk.workflow import investigate, staff
from aetherforge_core.swarm.memory_journal import MemoryJournal
from aetherforge_core.swarm.registry import SwarmRegistry


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    parser.add_argument("--simulate-failure", help="Capability whose first agent should fail")
    args = parser.parse_args()
    runs: list[dict[str, object]] = []
    complete = True
    for case in load_cases(Path(__file__).with_name("risk_cases.json")):
        journal = MemoryJournal()
        # A failure can only be simulated where that expertise is actually recruited.
        report, outcome = investigate(
            case,
            objective_id=uuid5(NAMESPACE_URL, case.id),
            registry=SwarmRegistry(staff(case, None, args.simulate_failure)),
            journal=journal,
            router=KeywordRouter(),
        )
        complete = complete and report.status == "awaiting_review"
        runs.append(
            {
                "report": report.model_dump(),
                "team": [f"{item.agent_name} ({item.capability})" for item in outcome.findings],
                "replacements": outcome.replacements,
                "recruitments": outcome.recruitments,
                "audit": [asdict(entry) for entry in journal.entries],
            }
        )
    result = {"scope": "synthetic_risk_swarm_rule_based", "model_calls": 0, "runs": runs}
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output is None:
        sys.stdout.write(encoded)
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
