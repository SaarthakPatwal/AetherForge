from uuid import uuid4

import pytest
from aetherforge_core.domain.task_dependency import TaskDependency


def test_task_dependency_accepts_distinct_task_ids() -> None:
    dependency = TaskDependency(
        task_id=uuid4(),
        depends_on_task_id=uuid4(),
    )

    assert dependency.task_id != dependency.depends_on_task_id


def test_task_dependency_rejects_self_dependency() -> None:
    task_id = uuid4()

    with pytest.raises(ValueError, match="cannot depend on itself"):
        TaskDependency(
            task_id=task_id,
            depends_on_task_id=task_id,
        )
