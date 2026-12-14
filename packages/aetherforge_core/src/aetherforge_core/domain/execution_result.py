"""Domain contracts for test execution outcomes."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class ExecutionPhase(StrEnum):
    """Identifies when the test run occurred."""

    BASELINE = "baseline"
    PATCHED = "patched"


@dataclass(frozen=True, slots=True)
class TestResult:
    """Records the result of a test execution."""

    task_id: UUID
    phase: ExecutionPhase
    passed: bool
    exit_code: int
    duration_ms: int
    summary: str
    evidence_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        """Reject incomplete or invalid execution results."""
        if self.duration_ms < 0:
            raise ValueError("Test duration cannot be negative.")
        if not self.summary.strip():
            raise ValueError("Test result summary must not be blank.")
