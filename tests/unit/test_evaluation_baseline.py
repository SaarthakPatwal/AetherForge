"""Evidence checks for the controlled fixture baseline report."""

from evaluation.run_baseline import build_report, summarize_case


def sample_payload() -> dict[str, object]:
    return {
        "fixture": "parser_repair",
        "verified": True,
        "baseline": {"exit_code": 1, "duration_ms": 21},
        "patched": {"exit_code": 0, "duration_ms": 18},
        "diff_sha256": "a" * 64,
        "image": "python@sha256:" + "b" * 64,
    }


def test_summary_requires_matching_evidence_and_process_exit() -> None:
    payload = sample_payload()
    passed = summarize_case("parser_repair", payload, 0)
    assert passed["passed"] is True
    assert passed["baseline_exit_code"] == 1

    payload["patched"] = {"exit_code": 1, "duration_ms": 18}
    assert summarize_case("parser_repair", payload, 0)["passed"] is False
    assert summarize_case("pagination_repair", sample_payload(), 0)["passed"] is False
    assert summarize_case("parser_repair", sample_payload(), 1)["passed"] is False


def test_aggregate_counts_failed_cases_without_claiming_model_quality() -> None:
    report = build_report(
        [
            {"fixture": "parser_repair", "passed": True},
            {"fixture": "pagination_repair", "passed": False},
        ]
    )
    assert report["case_count"] == 2
    assert report["passed_count"] == 1
    assert report["pass_rate"] == 0.5
    assert report["model_calls"] == 0
    assert report["fine_tuned_model_evaluated"] is False
