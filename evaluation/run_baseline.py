"""Replay every recorded reference fix in the sandbox. No model is involved.

This checks the verification boundary itself; ``run_repair_agents.py`` measures a model.
Run from the repository root: ``uv run python -m evaluation.run_baseline``.
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from aetherforge_core.repair.cases import load_repair_cases, read_source
from aetherforge_core.repair.sandbox import verify_patch

ROOT = Path(__file__).resolve().parent.parent


def main(argv: Sequence[str] | None = None) -> int:
    recorded = [case for case in load_repair_cases(ROOT) if case.reference_diff is not None]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[case.id for case in recorded])
    args = parser.parse_args(argv)
    results = [
        verify_patch(ROOT, case, read_source(ROOT, case.reference_diff or ""))
        for case in recorded
        if args.case in {None, case.id}
    ]
    print(json.dumps({"model_calls": 0, "cases": [asdict(item) for item in results]}, indent=2))
    return 0 if all(item.verified for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
