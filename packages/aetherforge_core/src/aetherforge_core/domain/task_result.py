"""Domain contract for an agent's task outcome."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TaskResult:
    """Records an agent's outcome for an assigned task."""

    task_id: UUID
    agent_id: UUID
    summary: str
    succeeded: bool
    evidence_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        """Reject results without a summary."""
        if not self.summary.strip():
            raise ValueError("Task result summary must not be blank.")
