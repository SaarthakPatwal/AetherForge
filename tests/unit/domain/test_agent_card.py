from uuid import uuid4

import pytest
from aetherforge_core.domain.agent_card import AgentCard


def test_agent_card_accepts_valid_details() -> None:
    card = AgentCard(
        id=uuid4(),
        name="Python Repair Agent",
        version="1.0.0",
        capabilities=("python_debugging", "code_repair"),
        allowed_tools=("read_file", "search_code"),
    )

    assert card.name == "Python Repair Agent"
    assert card.capabilities == ("python_debugging", "code_repair")


@pytest.mark.parametrize(
    ("name", "version", "capabilities", "allowed_tools"),
    [
        (" ", "1.0.0", ("python_debugging",), ()),
        ("Python Repair Agent", "", ("python_debugging",), ()),
        ("Python Repair Agent", "1.0.0", (), ()),
        ("Python Repair Agent", "1.0.0", (" ",), ()),
        ("Python Repair Agent", "1.0.0", ("python_debugging",), (" ",)),
    ],
)
def test_agent_card_rejects_invalid_details(
    name: str,
    version: str,
    capabilities: tuple[str, ...],
    allowed_tools: tuple[str, ...],
) -> None:
    with pytest.raises(ValueError):
        AgentCard(
            id=uuid4(),
            name=name,
            version=version,
            capabilities=capabilities,
            allowed_tools=allowed_tools,
        )
