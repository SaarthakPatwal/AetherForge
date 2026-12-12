"""Domain contract for a human review decision."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class ReviewOutcome(StrEnum):
    """Available human review outcomes."""

    APPROVE = "approve"
    REJECT = "reject"
    INVESTIGATE = "investigate"


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    """Records a human's decision about a run's proposed result."""

    id: UUID
    run_id: UUID
    outcome: ReviewOutcome
    comment: str | None = None

    def __post_init__(self) -> None:
        """Require an explanation when rejecting or requesting investigation."""
        if self.outcome in (ReviewOutcome.REJECT, ReviewOutcome.INVESTIGATE):
            if self.comment is None or not self.comment.strip():
                raise ValueError(
                    "A comment is required when rejecting or requesting investigation."
                )
