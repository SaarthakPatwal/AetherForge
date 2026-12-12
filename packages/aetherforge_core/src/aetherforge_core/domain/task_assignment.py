"""Domain contract linking a task to an assigned agent."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TaskAssignment:
    """Records which agent version is assigned to a task."""

    id: UUID
    task_id: UUID
    agent_id: UUID
    agent_version: str

    def __post_init__(self) -> None:
        """Reject an assignment without an agent version."""
        if not self.agent_version.strip():
            raise ValueError("Agent version must not be blank.")
