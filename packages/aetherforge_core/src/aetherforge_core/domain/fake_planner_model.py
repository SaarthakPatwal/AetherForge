"""Deterministic local planning model for development and integration tests."""

from uuid import UUID, uuid5

from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_dependency import TaskDependency
from aetherforge_core.domain.task_plan import TaskPlan


class DeterministicFakePlannerModel:
    """Return the same inspection, repair, and review plan for an objective."""

    def create_plan(self, *, objective_id: UUID, objective: str) -> TaskPlan:
        """Build a stable plan without network access or external model credentials."""
        normalized_objective = objective.strip()
        if not normalized_objective:
            raise ValueError("Objective must not be blank.")

        inspect_id = uuid5(objective_id, "aetherforge.fake-plan.inspect")
        repair_id = uuid5(objective_id, "aetherforge.fake-plan.repair")
        review_id = uuid5(objective_id, "aetherforge.fake-plan.review")
        tasks = (
            Task(
                id=inspect_id,
                objective_id=objective_id,
                title="Inspect the repository behavior",
                description=(
                    f"Inspect the authorized repository for evidence related to: "
                    f"{normalized_objective}"
                ),
                required_capabilities=("python.inspect",),
            ),
            Task(
                id=repair_id,
                objective_id=objective_id,
                title="Propose a focused repair",
                description=(
                    f"Use inspection findings to propose a bounded change for: "
                    f"{normalized_objective}"
                ),
                required_capabilities=("python.repair",),
            ),
            Task(
                id=review_id,
                objective_id=objective_id,
                title="Review the proposed repair",
                description=(
                    "Independently review the proposed change and its supporting evidence."
                ),
                required_capabilities=("python.review",),
            ),
        )
        return TaskPlan(
            objective_id=objective_id,
            tasks=tasks,
            dependencies=(
                TaskDependency(repair_id, inspect_id),
                TaskDependency(review_id, repair_id),
            ),
        )
