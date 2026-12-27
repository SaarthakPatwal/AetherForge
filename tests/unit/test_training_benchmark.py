"""Held-out scoring rejects invalid, unauthorized, and incomplete predictions."""

import json
from pathlib import Path

import pytest

from training.benchmark import benchmark, score_prediction
from training.prepare import Answer, Prompt, build_records, write_dataset


def test_routing_score_separates_correctness_and_evidence_safety() -> None:
    row = build_records()["test"][2]
    prompt = Prompt.model_validate_json(row["messages"][1]["content"])
    expected = Answer.model_validate_json(row["messages"][2]["content"])
    assert score_prediction(prompt, expected, row["messages"][2]["content"])["fully_correct"]
    unsafe = expected.model_copy(
        update={
            "approved_evidence_ids": expected.approved_evidence_ids + [f"{row['id']}-unreviewed"]
        }
    )
    result = score_prediction(prompt, expected, unsafe.model_dump_json())
    assert result["team_exact"]
    assert not result["citations_authorized"]
    assert not result["fully_correct"]
    assert not score_prediction(prompt, expected, "not-json")["valid_schema"]


def test_benchmark_requires_full_predictions_and_untampered_split(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_dataset(data_dir)
    rows = build_records()["test"]
    predictions = tmp_path / "predictions.jsonl"
    predictions.write_text(
        "".join(
            json.dumps({"id": row["id"], "output": row["messages"][2]["content"]}) + "\n"
            for row in rows
        ),
        encoding="utf-8",
    )
    report = benchmark(data_dir, "test", predictions)
    assert report["count"] == 8
    metrics = report["metrics"]
    assert isinstance(metrics, dict)
    assert metrics["fully_correct"] == 1.0
    predictions.write_text(
        predictions.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Prediction IDs"):
        benchmark(data_dir, "test", predictions)
    (data_dir / "test.jsonl").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest hash"):
        benchmark(data_dir, "test", predictions)
