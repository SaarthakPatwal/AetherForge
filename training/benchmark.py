"""Score specialist routing for the base model, the adapter, and the keyword baseline."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from aetherforge_core.risk.routing import KeywordRouter
from pydantic import BaseModel, ConfigDict

from training.prepare import Example
from training.routing_task import SPECIALISTS, Specialist, parse_answer

Split = Literal["validation", "test", "challenge"]
DATA = Path("training/data")


class CaseInput(BaseModel):
    signal: str
    records: list[str]


class ChallengeCase(CaseInput):
    model_config = ConfigDict(extra="forbid")
    id: str
    labels: list[Specialist]


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    output: str


@dataclass(frozen=True, slots=True)
class LabeledCase:
    id: str
    signal: str
    records: tuple[str, ...]
    labels: frozenset[Specialist]


def load_split(data_dir: Path, split: Split) -> tuple[list[LabeledCase], str]:
    """Load a split and its hash; generated splits must match the manifest."""
    if split == "challenge":
        content = (data_dir / "challenge_cases.json").read_bytes().replace(b"\r\n", b"\n")
        rows = [ChallengeCase.model_validate(row) for row in json.loads(content)]
        cases = [
            LabeledCase(row.id, row.signal, tuple(row.records), frozenset(row.labels))
            for row in rows
        ]
        return cases, hashlib.sha256(content).hexdigest()
    content = (data_dir / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n")
    digest = hashlib.sha256(content).hexdigest()
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest["splits"][split]["sha256"] != digest:
        raise ValueError("The split does not match its manifest hash.")
    cases: list[LabeledCase] = []
    for line in content.decode("utf-8").splitlines():
        row: Example = json.loads(line)
        case = CaseInput.model_validate_json(row["messages"][1]["content"])
        answer = parse_answer(row["messages"][2]["content"])
        if answer is None:
            raise ValueError("A stored target is invalid.")
        cases.append(
            LabeledCase(row["id"], case.signal, tuple(case.records), frozenset(answer.specialists))
        )
    return cases, digest


def score(
    cases: list[LabeledCase], predicted: dict[str, frozenset[Specialist] | None]
) -> dict[str, object]:
    """Invalid answers count as selecting nobody, so they lower recall and exact match."""
    if predicted.keys() != {case.id for case in cases}:
        raise ValueError("Prediction IDs must match the split exactly.")
    totals = {name: {"tp": 0, "fp": 0, "fn": 0} for name in SPECIALISTS}
    exact = valid = 0
    for case in cases:
        answer = predicted[case.id]
        valid += answer is not None
        exact += answer == case.labels
        for name in SPECIALISTS:
            chosen, wanted = name in (answer or frozenset()), name in case.labels
            totals[name]["tp"] += chosen and wanted
            totals[name]["fp"] += chosen and not wanted
            totals[name]["fn"] += wanted and not chosen
    pooled = {key: sum(item[key] for item in totals.values()) for key in ("tp", "fp", "fn")}
    return {
        "valid_schema": round(valid / len(cases), 4),
        "exact_team": round(exact / len(cases), 4),
        "micro_f1": _f1(pooled),
        "per_specialist_f1": {name: _f1(item) for name, item in totals.items()},
        # Too few specialists hides risk; too many wastes work.
        "missed_specialists": pooled["fn"],
        "unneeded_specialists": pooled["fp"],
    }


def _f1(counts: dict[str, int]) -> float:
    total = 2 * counts["tp"] + counts["fp"] + counts["fn"]
    return round(2 * counts["tp"] / total, 4) if total else 0.0


def keyword_predictions(cases: list[LabeledCase]) -> dict[str, frozenset[Specialist] | None]:
    router = KeywordRouter()
    return {
        case.id: frozenset(
            name
            for name in SPECIALISTS
            if name in router.route(case.signal, case.records).specialists
        )
        for case in cases
    }


def file_predictions(path: Path) -> dict[str, frozenset[Specialist] | None]:
    output: dict[str, frozenset[Specialist] | None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = Prediction.model_validate_json(line)
        if row.id in output:
            raise ValueError("Prediction IDs must be unique.")
        answer = parse_answer(row.output)
        output[row.id] = frozenset(answer.specialists) if answer else None
    return output


def compare(data_dir: Path, split: Split, files: dict[str, Path]) -> dict[str, object]:
    """Score every system on the same cases."""
    cases, digest = load_split(data_dir, split)
    systems = {"keyword_rules": score(cases, keyword_predictions(cases))}
    for name, path in files.items():
        systems[name] = score(cases, file_predictions(path))
    return {"split": split, "cases": len(cases), "sha256": digest, "systems": systems}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("validation", "test", "challenge"), required=True)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--base", type=Path, help="Base model predictions (JSONL)")
    parser.add_argument("--adapter", type=Path, help="Adapter predictions (JSONL)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    files = {name: path for name, path in (("base", args.base), ("adapter", args.adapter)) if path}
    encoded = json.dumps(compare(args.data_dir, args.split, files), indent=2) + "\n"
    if args.output:
        args.output.write_bytes(encoded.encode("utf-8"))
    print(encoded, end="")


if __name__ == "__main__":
    main()
