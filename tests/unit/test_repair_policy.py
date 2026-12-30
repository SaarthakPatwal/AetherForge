"""Which files, patches, and requests may ever reach the sandbox."""

import json
from pathlib import Path

import pytest
from aetherforge_core.repair.cases import load_repair_cases, match_case, read_source
from aetherforge_core.repair.patching import PatchRejected, build_patch

from tests.support import RIGHT_FIX, ROOT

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
