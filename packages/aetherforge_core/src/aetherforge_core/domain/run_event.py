"""Domain contract for an auditable event in a run."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RunEvent:
    """Records one timestamped event associated with a run."""

    id: UUID
    run_id: UUID
    sequence: int
    event_type: str
    occurred_at: datetime
    summary: str

    def __post_init__(self) -> None:
        """Reject events with invalid sequence, text, or timestamp."""
        if self.sequence < 1:
            raise ValueError("Event sequence must be positive.")
        if not self.event_type.strip():
            raise ValueError("Event type must not be blank.")
        if not self.summary.strip():
            raise ValueError("Event summary must not be blank.")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("Event timestamp must include a timezone.")
