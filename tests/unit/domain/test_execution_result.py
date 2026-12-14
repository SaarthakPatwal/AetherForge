from uuid import uuid4

import pytest
from aetherforge_core.domain.execution_result import ExecutionPhase
from aetherforge_core.domain.execution_result import TestResult as DomainTestResult


def test_test_result_accepts_valid_values() -> None:
    result = DomainTestResult(
        task_id=uuid4(),
        phase=ExecutionPhase.PATCHED,
        passed=True,
        exit_code=0,
        duration_ms=1250,
        summary="All selected tests passed.",
        evidence_ids=(uuid4(),),
    )

    assert result.phase is ExecutionPhase.PATCHED
    assert result.passed is True


@pytest.mark.parametrize(
    ("duration_ms", "summary"),
    [
        (-1, "Tests failed."),
        (100, " "),
    ],
)
def test_test_result_rejects_invalid_values(
    duration_ms: int,
    summary: str,
) -> None:
    with pytest.raises(ValueError):
        DomainTestResult(
            task_id=uuid4(),
            phase=ExecutionPhase.BASELINE,
            passed=False,
            exit_code=1,
            duration_ms=duration_ms,
            summary=summary,
        )
