from uuid import uuid4

import pytest
from aetherforge_core.domain.tool_result import ToolResult as DomainToolResult


def test_tool_result_accepts_success() -> None:
    result = DomainToolResult(
        request_id=uuid4(),
        succeeded=True,
        output_json='{"matches": 3}',
    )

    assert result.succeeded is True


def test_tool_result_accepts_failure_with_error() -> None:
    result = DomainToolResult(
        request_id=uuid4(),
        succeeded=False,
        output_json="null",
        error="Repository search timed out.",
    )

    assert result.error == "Repository search timed out."


@pytest.mark.parametrize(
    ("succeeded", "output_json", "error"),
    [
        (True, "{invalid json}", None),
        (True, "{}", "unexpected error"),
        (False, "null", None),
        (False, "null", " "),
    ],
)
def test_tool_result_rejects_invalid_values(
    succeeded: bool,
    output_json: str,
    error: str | None,
) -> None:
    with pytest.raises(ValueError):
        DomainToolResult(
            request_id=uuid4(),
            succeeded=succeeded,
            output_json=output_json,
            error=error,
        )
