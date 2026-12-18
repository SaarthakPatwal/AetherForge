"""Provider-independent interface for structured task planning."""

from typing import Protocol
from uuid import UUID

from aetherforge_core.domain.task_plan import TaskPlan


class PlannerModel(Protocol):
    """Create a typed plan from a persisted objective."""

    def create_plan(self, *, objective_id: UUID, objective: str) -> TaskPlan:
        """Return validated tasks and dependencies for an objective."""
        ...
