from uuid import uuid4

import pytest
from aetherforge_core.domain.task_assignment import TaskAssignment


def test_task_assignment_accepts_valid_values() -> None:
    assignment = TaskAssignment(
        id=uuid4(),
        task_id=uuid4(),
        agent_id=uuid4(),
        agent_version="1.0.0",
    )

    assert assignment.agent_version == "1.0.0"


def test_task_assignment_rejects_blank_agent_version() -> None:
    with pytest.raises(ValueError, match="Agent version must not be blank"):
        TaskAssignment(
            id=uuid4(),
            task_id=uuid4(),
            agent_id=uuid4(),
            agent_version=" ",
        )
