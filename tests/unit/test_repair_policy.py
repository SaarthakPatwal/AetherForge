"""Which files, patches, and requests may ever reach the sandbox."""

import json
from pathlib import Path

import pytest
from aetherforge_core.repair.cases import load_repair_cases, match_case, read_source, source_hash
from aetherforge_core.repair.patching import PatchRejected, build_patch
from aetherforge_core.repair.sandbox import Verification

from evaluation import fixed_runner
from tests.support import RIGHT_FIX, ROOT, scripted_verifier

CASES = load_repair_cases(ROOT)
TARGET = "evaluation/backoff_repair/backoff.py"
ORIGINAL = read_source(ROOT, TARGET)


def test_objectives_match_only_clear_approved_cases() -> None:
    names = {case.objective: case.id for case in CASES}
    assert {
        text: case.id for text in names if (case := match_case(text, CASES)) is not None
    } == names
    assert match_case("Rewrite the billing system", CASES) is None
    # Equally good matches are ambiguous, so code refuses to guess.
    assert match_case("pagination parser", CASES) is None


def test_catalog_refuses_files_outside_the_evaluation_folder(tmp_path: Path) -> None:
    row = json.loads((ROOT / "evaluation/repair_cases.json").read_text(encoding="utf-8"))[0]
    (tmp_path / "evaluation").mkdir()
    catalog = tmp_path / "evaluation/repair_cases.json"
    catalog.write_text(json.dumps([{**row, "target": "../secrets.py"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="inside the evaluation folder"):
        load_repair_cases(tmp_path)


def test_policy_accepts_a_small_fix_as_a_reviewable_diff() -> None:
    diff = build_patch(TARGET, ORIGINAL, RIGHT_FIX)
    assert diff.startswith(f"diff --git a/{TARGET} b/{TARGET}\n")
    assert "+    return min(cap, base * 2 ** (attempt - 1))" in diff


@pytest.mark.parametrize(
    "proposal",
    [
        ORIGINAL,
        "def broken(:\n",
        RIGHT_FIX.replace("retry_delay", "other_name"),
        "import os\n" + RIGHT_FIX,
        "from subprocess import run\n" + RIGHT_FIX,
        RIGHT_FIX.replace("min(cap", "eval('cap'"),
        RIGHT_FIX.replace("min(cap,", "min(cap.__class__(1),"),
        RIGHT_FIX + "# filler\n" * 200,
    ],
)
def test_policy_rejects_unsafe_or_unreviewable_files(proposal: str) -> None:
    with pytest.raises(PatchRejected):
        build_patch(TARGET, ORIGINAL, proposal)


def test_hosted_runner_verifies_only_recorded_fixes(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    verifier = scripted_verifier(lambda diff: True)

    def fake(root: Path, case: object, diff: str) -> Verification:
        calls.append(diff)
        return verifier(CASES[0], diff)

    monkeypatch.setattr(fixed_runner, "verify_patch", fake)
    recorded = CASES[0]
    diff = read_source(ROOT, recorded.reference_diff or "")
    good: dict[str, object] = {"case_id": recorded.id, "diff_hash": source_hash(diff)}
    assert fixed_runner.verify_recorded_fix(json.dumps(good).encode())["verified"] is True
    for bad in (
        b"not json",
        b"[]",
        json.dumps({**good, "diff": "anything"}).encode(),
        json.dumps({**good, "diff_hash": "0" * 64}).encode(),
        json.dumps({**good, "case_id": "backoff"}).encode(),
        json.dumps({"case_id": recorded.id}).encode(),
    ):
        with pytest.raises(fixed_runner.RequestRejected):
            fixed_runner.verify_recorded_fix(bad)
    assert calls == [diff]
