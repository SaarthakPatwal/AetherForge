"""Domain contract for a unit of work assigned to an agent."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Task:
    """A bounded piece of work within an objective."""

    id: UUID
    objective_id: UUID
    title: str
    description: str
    required_capabilities: tuple[str, ...]
    # The run continues without an optional task if nobody can finish it.
    optional: bool = False

    def __post_init__(self) -> None:
        """Reject tasks without a title, description, or capability."""
        if not self.title.strip():
            raise ValueError("Task title must not be blank.")
        if not self.description.strip():
            raise ValueError("Task description must not be blank.")
        if not self.required_capabilities:
            raise ValueError("Task must have at least one required capability.")
        if any(not capability.strip() for capability in self.required_capabilities):
            raise ValueError("Required capabilities must not be blank.")
