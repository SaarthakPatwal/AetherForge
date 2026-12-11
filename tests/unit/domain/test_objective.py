from uuid import uuid4

import pytest
from aetherforge_core.domain.objective import Objective


def test_objective_accepts_a_nonblank_description() -> None:
    objective = Objective(
        id=uuid4(),
        repository_id=uuid4(),
        description="Fix the login failure and add a regression test.",
    )

    assert objective.description == "Fix the login failure and add a regression test."


@pytest.mark.parametrize("description", ["", "   ", "\t\n"])
def test_objective_rejects_a_blank_description(description: str) -> None:
    with pytest.raises(ValueError, match="description must not be blank"):
        Objective(
            id=uuid4(),
            repository_id=uuid4(),
            description=description,
        )
