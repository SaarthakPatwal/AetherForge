"""Synthetic adapter examples remain group-disjoint and evidence-grounded."""

import json
from copy import deepcopy

import pytest

from training.prepare import build_records, validate_records


def test_training_splits_hold_out_whole_case_families() -> None:
    records = build_records()
    assert {split: len(rows) for split, rows in records.items()} == {
        "train": 32,
        "validation": 8,
        "test": 8,
    }
    families = [{row["family"] for row in rows} for rows in records.values()]
    assert all(
        left.isdisjoint(right) for i, left in enumerate(families) for right in families[i + 1 :]
    )
    assert all(
        row["source"].startswith("Project-authored") for rows in records.values() for row in rows
    )


def test_training_validator_rejects_unapproved_citation() -> None:
    records = deepcopy(build_records())
    row = records["train"][2]
    target = json.loads(row["messages"][2]["content"])
    target["approved_evidence_ids"].append(f"{row['id']}-unreviewed")
    row["messages"][2]["content"] = json.dumps(target)
    with pytest.raises(ValueError, match="unapproved"):
        validate_records(records)


def test_training_validator_rejects_family_leakage() -> None:
    records = deepcopy(build_records())
    records["validation"][0]["family"] = records["train"][0]["family"]
    with pytest.raises(ValueError, match="leakage"):
        validate_records(records)
