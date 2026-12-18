"""Unit tests for the deterministic fake planning model."""

from uuid import uuid4

from aetherforge_core.domain.fake_planner_model import DeterministicFakePlannerModel


def test_fake_planner_returns_repeatable_typed_plan() -> None:
    objective_id = uuid4()
    objective = "Repair a parser regression."
    planner = DeterministicFakePlannerModel()

    first = planner.create_plan(objective_id=objective_id, objective=objective)
    second = planner.create_plan(objective_id=objective_id, objective=objective)

    assert first == second
    assert [task.required_capabilities for task in first.tasks] == [
        ("python.inspect",),
        ("python.repair",),
        ("python.review",),
    ]
    assert len(first.dependencies) == 2
    assert objective in first.tasks[0].description
