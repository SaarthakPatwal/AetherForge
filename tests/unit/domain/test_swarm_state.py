from uuid import uuid4

import pytest
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.swarm_state import SwarmState, SwarmStatus


def test_swarm_state_defaults_to_queued() -> None:
    state = SwarmState(
        run_id=uuid4(),
        objective_id=uuid4(),
        limits=RunLimits(
            max_duration_seconds=300,
            max_retries=2,
            max_tool_calls=20,
        ),
    )

    assert state.status is SwarmStatus.QUEUED
    assert state.task_ids == ()


def test_swarm_state_rejects_duplicate_task_ids() -> None:
    task_id = uuid4()

    with pytest.raises(ValueError, match="must not contain duplicates"):
        SwarmState(
            run_id=uuid4(),
            objective_id=uuid4(),
            limits=RunLimits(300, 2, 20),
            task_ids=(task_id, task_id),
        )


def test_swarm_state_rejects_duplicate_assignment_ids() -> None:
    assignment_id = uuid4()

    with pytest.raises(ValueError, match="must not contain duplicates"):
        SwarmState(
            run_id=uuid4(),
            objective_id=uuid4(),
            limits=RunLimits(300, 2, 20),
            assignment_ids=(assignment_id, assignment_id),
        )


def test_swarm_state_rejects_duplicate_result_ids() -> None:
    result_id = uuid4()

    with pytest.raises(ValueError, match="must not contain duplicates"):
        SwarmState(
            run_id=uuid4(),
            objective_id=uuid4(),
            limits=RunLimits(300, 2, 20),
            result_ids=(result_id, result_id),
        )
