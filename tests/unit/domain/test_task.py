from uuid import uuid4

import pytest
from aetherforge_core.domain.task import Task


def test_task_accepts_valid_values() -> None:
    task = Task(
        id=uuid4(),
        objective_id=uuid4(),
        title="Inspect login failure",
        description="Find the cause of the authentication error.",
        required_capabilities=("python_debugging",),
    )

    assert task.title == "Inspect login failure"


@pytest.mark.parametrize(
    ("title", "description", "capabilities"),
    [
        (" ", "Find the cause.", ("python_debugging",)),
        ("Inspect login failure", " ", ("python_debugging",)),
        ("Inspect login failure", "Find the cause.", ()),
        ("Inspect login failure", "Find the cause.", (" ",)),
    ],
)
def test_task_rejects_invalid_values(
    title: str,
    description: str,
    capabilities: tuple[str, ...],
) -> None:
    with pytest.raises(ValueError):
        Task(
            id=uuid4(),
            objective_id=uuid4(),
            title=title,
            description=description,
            required_capabilities=capabilities,
        )
