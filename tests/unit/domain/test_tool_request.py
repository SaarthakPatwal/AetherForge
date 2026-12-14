from uuid import uuid4

import pytest
from aetherforge_core.domain.tool_request import ToolRequest


def test_tool_request_accepts_valid_values() -> None:
    request = ToolRequest(
        id=uuid4(),
        run_id=uuid4(),
        task_id=uuid4(),
        tool_name="search_repository",
        arguments_json='{"query": "authentication"}',
    )

    assert request.tool_name == "search_repository"


@pytest.mark.parametrize(
    ("tool_name", "arguments_json"),
    [
        (" ", '{"query": "authentication"}'),
        ("search_repository", "{invalid json}"),
        ("search_repository", '["authentication"]'),
    ],
)
def test_tool_request_rejects_invalid_values(
    tool_name: str,
    arguments_json: str,
) -> None:
    with pytest.raises(ValueError):
        ToolRequest(
            id=uuid4(),
            run_id=uuid4(),
            task_id=uuid4(),
            tool_name=tool_name,
            arguments_json=arguments_json,
        )
