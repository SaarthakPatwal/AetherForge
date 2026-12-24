"""Advisory review must reject contradictory verification evidence."""

from aetherforge_api.automated_reviewer import FixedPolicyReviewer
from aetherforge_api.pagination_agent import CheckResult, VerifiedRepair


def verified_repair() -> VerifiedRepair:
    return VerifiedRepair(
        fixture="pagination_repair",
        verified=True,
        diff="+return (items + size - 1) // size\n",
        diff_sha256="a" * 64,
        image="python@sha256:" + "b" * 64,
        source_hash="c" * 64,
        baseline=CheckResult(exit_code=1, duration_ms=10, output="FAILED"),
        patched=CheckResult(exit_code=0, duration_ms=10, output="OK"),
    )


def test_fixed_reviewer_flags_failed_patch_despite_success_claim() -> None:
    reviewer = FixedPolicyReviewer()
    repair = verified_repair()
    assert reviewer.assess(repair).verdict == "pass"
    repair.patched.exit_code = 1
    repair.patched.output = "OK"
    assert reviewer.assess(repair).verdict == "concern"


def test_fixed_reviewer_flags_unexpected_patch_formula() -> None:
    repair = verified_repair()
    repair.diff = "+return items // size\n"
    assert FixedPolicyReviewer().assess(repair).verdict == "concern"
