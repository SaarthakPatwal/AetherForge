"""A local project may be read and tested, but only one file of it can change."""

import os
from dataclasses import replace
from pathlib import Path

import pytest
from aetherforge_core.repair.cases import RepairCase
from aetherforge_core.repair.local import copy_project, load_local_cases, save_local_cases
from aetherforge_core.repair.patching import PatchRejected, build_patch
from aetherforge_core.repair.sandbox import SandboxError, check_baseline, verify_patch

BROKEN = '''import os


def total(prices: list[float]) -> float:
    """Add every price."""
    return sum(prices[1:]) if os.name else 0.0
'''
FIXED = BROKEN.replace("prices[1:]", "prices")
TESTS = """import unittest

from shop.cart import total


class CartTests(unittest.TestCase):
    def test_adds_every_price(self) -> None:
        self.assertEqual(total([1, 2]), 3)

    def test_empty(self) -> None:
        self.assertEqual(total([]), 0)
"""


def project(folder: Path) -> RepairCase:
    for name, text in {
        "shop/__init__.py": "",
        "shop/cart.py": BROKEN,
        "tests/__init__.py": "",
        "tests/test_cart.py": TESTS,
        ".env": "KEY=secret",
        ".git/config": "private",
        "server.pem": "private",
    }.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return RepairCase(
        id="local-shop-cart",
        title="Cart total drops the first price",
        objective="Fix the cart total.",
        target="shop/cart.py",
        checks="tests/test_cart.py",
        expected_tests=0,
        keywords=("cart",),
        project=str(folder),
    )


def test_the_sandbox_copy_leaves_secrets_and_history_behind(tmp_path: Path) -> None:
    project(tmp_path / "source")
    copy_project(tmp_path / "source", tmp_path / "copy")
    copied = {p.relative_to(tmp_path / "copy").as_posix() for p in (tmp_path / "copy").rglob("*")}
    assert "shop/cart.py" in copied and "tests/test_cart.py" in copied
    assert not {".env", ".git", "server.pem"} & copied


def test_cases_round_trip_and_stay_inside_the_project(tmp_path: Path) -> None:
    case = project(tmp_path / "source")
    catalog = tmp_path / "local_cases.json"
    save_local_cases(catalog, (case,))
    assert load_local_cases(catalog) == (case,)
    assert load_local_cases(tmp_path / "absent.json") == ()
    for bad in (
        replace(case, target="../outside.py"),
        replace(case, target=case.checks),
        replace(case, id="backoff"),
        replace(case, runner="shell"),
    ):
        save_local_cases(catalog, (bad,))
        with pytest.raises(ValueError):
            load_local_cases(catalog)


def test_a_patch_may_keep_the_files_imports_but_not_add_risky_ones(tmp_path: Path) -> None:
    assert "+    return sum(prices) if os.name" in build_patch("shop/cart.py", BROKEN, FIXED)
    for proposal in ("import subprocess\n" + FIXED, FIXED.replace("os.name", "open('x')")):
        with pytest.raises(PatchRejected):
            build_patch("shop/cart.py", BROKEN, proposal)


@pytest.mark.skipif(os.getenv("AETHERFORGE_DOCKER_CASE") != "1", reason="needs Docker")
def test_the_projects_tests_fail_before_and_pass_after_the_patch(tmp_path: Path) -> None:
    case = project(tmp_path / "source")
    assert "FAILED" in check_baseline(case).output
    result = verify_patch(tmp_path, case, build_patch(case.target, BROKEN, FIXED))
    assert result.verified and result.baseline.exit_code == 1
    still_wrong = BROKEN.replace("prices[1:]", "prices[2:]")
    assert not verify_patch(tmp_path, case, build_patch(case.target, BROKEN, still_wrong)).verified
    assert (tmp_path / "source/shop/cart.py").read_text(encoding="utf-8") == BROKEN

    (tmp_path / "source/shop/cart.py").write_text(FIXED, encoding="utf-8")
    with pytest.raises(SandboxError):
        check_baseline(case)
