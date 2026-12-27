"""Score base-model and adapter predictions on an unchanged held-out split."""

import argparse
import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from training.prepare import Answer, Message, Prompt


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    output: str


class Example(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    family: str
    source: str
    messages: list[Message]


class SplitDetail(BaseModel):
    rows: int
    families: list[str]
    sha256: str


class Manifest(BaseModel):
    splits: dict[str, SplitDetail]


def score_prediction(prompt: Prompt, expected: Answer, output: str) -> dict[str, bool]:
    """Count an invalid or ungrounded answer as a failure, not an exception."""
    empty = {
        "valid_schema": False,
        "team_exact": False,
        "citations_exact": False,
        "citations_authorized": False,
        "status_exact": False,
        "fully_correct": False,
    }
    try:
        actual = Answer.model_validate_json(output)
    except ValidationError, ValueError:
        return empty
    authorized = {item.id for item in prompt.evidence if item.approved}
    checks = {
        "valid_schema": True,
        "team_exact": actual.capabilities == expected.capabilities,
        "citations_exact": actual.approved_evidence_ids == expected.approved_evidence_ids,
        "citations_authorized": set(actual.approved_evidence_ids) <= authorized,
        "status_exact": actual.status == expected.status,
    }
    return {**checks, "fully_correct": all(checks.values())}


def _read_jsonl[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    return [
        model.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()
    ]


def benchmark(data_dir: Path, split: str, predictions_path: Path) -> dict[str, object]:
    manifest = Manifest.model_validate_json((data_dir / "manifest.json").read_bytes())
    if split not in manifest.splits:
        raise ValueError("Unknown dataset split.")
    data = (data_dir / f"{split}.jsonl").read_bytes()
    detail = manifest.splits[split]
    if hashlib.sha256(data).hexdigest() != detail.sha256:
        raise ValueError("Dataset split differs from the recorded manifest hash.")
    examples = _read_jsonl(data_dir / f"{split}.jsonl", Example)
    predictions = _read_jsonl(predictions_path, Prediction)
    expected_ids = {item.id for item in examples}
    predicted_ids = {item.id for item in predictions}
    if (
        len(examples) != detail.rows
        or len(expected_ids) != len(examples)
        or len(predicted_ids) != len(predictions)
        or predicted_ids != expected_ids
    ):
        raise ValueError("Prediction IDs must match the complete recorded split exactly.")
    by_id = {item.id: item.output for item in predictions}
    results: list[dict[str, object]] = []
    for item in examples:
        if [message["role"] for message in item.messages] != ["system", "user", "assistant"]:
            raise ValueError("Dataset messages have an invalid role order.")
        prompt = Prompt.model_validate_json(item.messages[1]["content"])
        expected = Answer.model_validate_json(item.messages[2]["content"])
        results.append(
            {
                "id": item.id,
                "family": item.family,
                **score_prediction(prompt, expected, by_id[item.id]),
            }
        )
    metrics = {
        key: sum(result[key] is True for result in results) / len(results)
        for key in (
            "valid_schema",
            "team_exact",
            "citations_exact",
            "citations_authorized",
            "status_exact",
            "fully_correct",
        )
    }
    return {
        "scope": "synthetic_risk_routing_model_predictions",
        "split": split,
        "dataset_sha256": detail.sha256,
        "count": len(results),
        "metrics": metrics,
        "cases": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("training/data"))
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = benchmark(args.data_dir, args.split, args.predictions)
    encoded = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
