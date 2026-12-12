from uuid import uuid4

import pytest
from aetherforge_core.domain.task_result import TaskResult


def test_task_result_accepts_valid_values() -> None:
    result = TaskResult(
        task_id=uuid4(),
        agent_id=uuid4(),
        summary="Located the failing authentication check.",
        succeeded=True,
        evidence_ids=(uuid4(),),
    )

    assert result.succeeded is True
    assert len(result.evidence_ids) == 1


def test_task_result_rejects_blank_summary() -> None:
    with pytest.raises(ValueError, match="summary must not be blank"):
        TaskResult(
            task_id=uuid4(),
            agent_id=uuid4(),
            summary=" ",
            succeeded=False,
        )
