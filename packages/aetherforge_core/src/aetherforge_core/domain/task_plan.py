"""Validated plan output from an objective planner."""

from dataclasses import dataclass
from uuid import UUID

from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_dependency import TaskDependency


@dataclass(frozen=True, slots=True)
class TaskPlan:
    """A complete set of tasks and dependency edges for one objective."""

    objective_id: UUID
    tasks: tuple[Task, ...]
    dependencies: tuple[TaskDependency, ...] = ()

    def __post_init__(self) -> None:
        """Reject plans with missing, duplicate, cross-objective, or cyclic tasks."""
        if not self.tasks:
            raise ValueError("A task plan must contain at least one task.")

        task_ids = [task.id for task in self.tasks]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("A task plan must not contain duplicate task IDs.")
        if any(task.objective_id != self.objective_id for task in self.tasks):
            raise ValueError("All planned tasks must belong to the plan objective.")

        task_id_set = set(task_ids)
        edges: set[tuple[UUID, UUID]] = set()
        adjacency: dict[UUID, set[UUID]] = {task_id: set() for task_id in task_ids}
        for dependency in self.dependencies:
            edge = (dependency.task_id, dependency.depends_on_task_id)
            if edge in edges:
                raise ValueError("A task plan must not contain duplicate dependencies.")
            if not set(edge).issubset(task_id_set):
                raise ValueError("Task dependencies must reference tasks in the plan.")
            edges.add(edge)
            adjacency[dependency.task_id].add(dependency.depends_on_task_id)

        visited: set[UUID] = set()
        visiting: set[UUID] = set()

        def visit(task_id: UUID) -> None:
            if task_id in visiting:
                raise ValueError("Task plan dependencies must not contain cycles.")
            if task_id in visited:
                return
            visiting.add(task_id)
            for prerequisite_id in adjacency[task_id]:
                visit(prerequisite_id)
            visiting.remove(task_id)
            visited.add(task_id)

        for task_id in task_ids:
            visit(task_id)
