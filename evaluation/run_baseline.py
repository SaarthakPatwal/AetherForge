"""Aggregate repeatable checks for the two bundled repair fixtures.

This measures controlled fixture verification, not agent or fine-tuned model quality.
Run from the repository root: ``uv run python evaluation/run_baseline.py``.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import cast

HERE = Path(__file__).resolve().parent
CASES = ("parser_repair", "pagination_repair")


def as_mapping(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    mapping = cast(dict[object, object], value)
    if not all(isinstance(key, str) for key in mapping):
        return None
    return cast(dict[str, object], mapping)


def summarize_case(name: str, payload: dict[str, object], exit_code: int) -> dict[str, object]:
    """Accept only a fully checked baseline/patched report as a success."""
    baseline = as_mapping(payload.get("baseline"))
    patched = as_mapping(payload.get("patched"))
    diff_hash = payload.get("diff_sha256")
    image = payload.get("image")
    valid: bool = bool(
        payload.get("fixture") == name
        and payload.get("verified") is True
        and exit_code == 0
        and baseline is not None
        and patched is not None
        and baseline.get("exit_code") == 1
        and patched.get("exit_code") == 0
        and isinstance(diff_hash, str)
        and len(diff_hash) == 64
        and all(char in "0123456789abcdef" for char in diff_hash)
        and isinstance(image, str)
        and image.startswith("python@sha256:")
    )
    return {
        "fixture": name,
        "passed": valid,
        "baseline_exit_code": baseline.get("exit_code") if baseline is not None else None,
        "patched_exit_code": patched.get("exit_code") if patched is not None else None,
        "baseline_duration_ms": baseline.get("duration_ms") if baseline is not None else None,
        "patched_duration_ms": patched.get("duration_ms") if patched is not None else None,
        "diff_sha256": diff_hash if isinstance(diff_hash, str) else None,
        "runner_base_image": image if isinstance(image, str) else None,
    }


def run_case(name: str) -> dict[str, object]:
    script = HERE / f"verify_{name}.py"
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=HERE.parent,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        raw: object = json.loads(result.stdout)
        payload = as_mapping(raw)
        if payload is None:
            raise ValueError("Expected a JSON object.")
        return summarize_case(name, payload, result.returncode)
    except subprocess.TimeoutExpired, json.JSONDecodeError, ValueError:
        return {
            "fixture": name,
            "passed": False,
            "error": "Verifier failed or returned invalid evidence.",
        }


def build_report(cases: list[dict[str, object]]) -> dict[str, object]:
    passed = sum(case.get("passed") is True for case in cases)
    return {
        "scope": "controlled_bundled_fixtures",
        "model_calls": 0,
        "fine_tuned_model_evaluated": False,
        "case_count": len(cases),
        "passed_count": passed,
        "pass_rate": passed / len(cases) if cases else 0.0,
        "cases": cases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    args = parser.parse_args()
    report = build_report([run_case(name) for name in CASES])
    encoded = json.dumps(report, indent=2) + "\n"
    if args.output is None:
        sys.stdout.write(encoded)
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0 if report["passed_count"] == report["case_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
