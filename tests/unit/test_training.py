"""Routing data stays leak-free, and scoring treats invalid answers as failures."""

import json
from pathlib import Path

import pytest

from tests.support import ROOT
from training.benchmark import DATA, compare, load_split, score
from training.prepare import (
    POOLS,
    Split,
    build_records,
    pool_sentences,
    validate_records,
    write_dataset,
)
from training.routing_task import parse_answer

SPLITS: tuple[Split, ...] = ("train", "validation", "test")


def test_checked_in_data_is_reproducible(tmp_path: Path) -> None:
    write_dataset(tmp_path)
    for name in (*(f"{split}.jsonl" for split in SPLITS), "manifest.json"):
        stored = (ROOT / DATA / name).read_bytes().replace(b"\r\n", b"\n")
        assert (tmp_path / name).read_bytes() == stored


def test_splits_share_no_wording_and_the_prompt_does_not_reveal_labels() -> None:
    records = build_records()
    validate_records(records)
    assert not pool_sentences("train") & pool_sentences("test")
    for split in SPLITS:
        names = {name for domain in POOLS[split].domains for name in domain}
        others: list[Split] = [item for item in SPLITS if item != split]
        text = " ".join(row["messages"][1]["content"] for item in others for row in records[item])
        assert not any(name in text for name in names)
    assert all(
        "risk." not in row["messages"][1]["content"] for rows in records.values() for row in rows
    )


def test_challenge_cases_are_separate_handwritten_text() -> None:
    cases, _ = load_split(ROOT / DATA, "challenge")
    training = (ROOT / DATA / "train.jsonl").read_text(encoding="utf-8")
    assert len(cases) == 24
    assert all(case.signal not in training for case in cases)


@pytest.mark.parametrize(
    ("text", "valid"),
    [
        ('{"specialists":["risk.policy"]}', True),
        ('```json\n{"specialists":["risk.policy"]}\n```', True),
        ('{"specialists":[]}', False),
        ('{"specialists":["risk.admin"]}', False),
        ('{"specialists":["risk.policy","risk.policy"]}', False),
        ("risk.policy", False),
    ],
)
def test_answers_are_validated(text: str, valid: bool) -> None:
    assert (parse_answer(text) is not None) is valid


def test_score_counts_invalid_answers_as_misses() -> None:
    cases, _ = load_split(ROOT / DATA, "test")
    perfect = score(cases, {case.id: case.labels for case in cases})
    assert perfect["exact_team"] == perfect["micro_f1"] == 1.0
    invalid = score(cases, {case.id: None for case in cases})
    assert invalid["valid_schema"] == invalid["micro_f1"] == 0.0
    with pytest.raises(ValueError, match="IDs"):
        score(cases, {})


@pytest.mark.parametrize("split", ["test", "challenge"])
def test_published_reports_match_their_saved_predictions(split: str) -> None:
    reports = ROOT / "training/reports"
    files = {name: reports / f"{name}_{split}_predictions.jsonl" for name in ("base", "adapter")}
    published = json.loads((reports / f"{split}.json").read_text(encoding="utf-8"))
    assert compare(ROOT / DATA, split, files) == published  # type: ignore[arg-type]
