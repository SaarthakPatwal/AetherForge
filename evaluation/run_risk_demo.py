"""Replay two synthetic investigations through the local capability registry."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from aetherforge_core.risk_catalog import load_cases
from aetherforge_core.risk_demo import default_registry, investigate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    args = parser.parse_args()
    source = Path(__file__).with_name("risk_cases.json")
    cases = load_cases(source)
    registry = default_registry()
    reports = [investigate(case, registry) for case in cases]
    result = {
        "scope": "synthetic_local_risk_demo",
        "model_calls": 0,
        "integrated_with_api": False,
        "reports": [asdict(report) for report in reports],
    }
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output is None:
        sys.stdout.write(encoded)
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0 if all(report.status == "awaiting_review" for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
