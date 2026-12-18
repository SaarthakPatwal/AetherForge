"""Unit tests for validated task plans."""

from uuid import UUID, uuid4

import pytest
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_dependency import TaskDependency
from aetherforge_core.domain.task_plan import TaskPlan


def make_task(objective_id: UUID, title: str) -> Task:
    """Create a valid task for plan validation tests."""
    return Task(
        id=uuid4(),
        objective_id=objective_id,
        title=title,
        description=f"{title} details",
        required_capabilities=("python.inspect",),
    )


def test_task_plan_accepts_valid_dependencies() -> None:
    objective_id = uuid4()
    inspect = make_task(objective_id, "Inspect")
    repair = make_task(objective_id, "Repair")

    plan = TaskPlan(
        objective_id=objective_id,
        tasks=(inspect, repair),
        dependencies=(TaskDependency(repair.id, inspect.id),),
    )

    assert plan.tasks == (inspect, repair)
    assert plan.dependencies == (TaskDependency(repair.id, inspect.id),)


def test_task_plan_rejects_empty_tasks() -> None:
    with pytest.raises(ValueError, match="at least one task"):
        TaskPlan(objective_id=uuid4(), tasks=())


def test_task_plan_rejects_dependencies_outside_plan() -> None:
    objective_id = uuid4()
    task = make_task(objective_id, "Inspect")

    with pytest.raises(ValueError, match="reference tasks in the plan"):
        TaskPlan(
            objective_id=objective_id,
            tasks=(task,),
            dependencies=(TaskDependency(task.id, uuid4()),),
        )


def test_task_plan_rejects_dependency_cycles() -> None:
    objective_id = uuid4()
    first = make_task(objective_id, "First")
    second = make_task(objective_id, "Second")

    with pytest.raises(ValueError, match="must not contain cycles"):
        TaskPlan(
            objective_id=objective_id,
            tasks=(first, second),
            dependencies=(
                TaskDependency(first.id, second.id),
                TaskDependency(second.id, first.id),
            ),
        )
