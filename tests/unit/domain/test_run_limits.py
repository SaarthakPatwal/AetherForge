import pytest
from aetherforge_core.domain.run_limits import RunLimits


def test_run_limits_accept_valid_values() -> None:
    limits = RunLimits(
        max_duration_seconds=300,
        max_retries=2,
        max_tool_calls=20,
    )

    assert limits.max_duration_seconds == 300


@pytest.mark.parametrize(
    ("duration", "retries", "tool_calls"),
    [
        (0, 2, 20),
        (300, -1, 20),
        (300, 2, 0),
    ],
)
def test_run_limits_reject_invalid_values(
    duration: int,
    retries: int,
    tool_calls: int,
) -> None:
    with pytest.raises(ValueError):
        RunLimits(
            max_duration_seconds=duration,
            max_retries=retries,
            max_tool_calls=tool_calls,
        )
