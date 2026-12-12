import pytest
from aetherforge_core.domain.capability_requirement import CapabilityRequirement


def test_capability_requirement_accepts_valid_values() -> None:
    requirement = CapabilityRequirement(
        name="python_debugging",
        reason="The task asks us to diagnose a Python bug.",
    )

    assert requirement.required is True


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("", "The task needs this capability."),
        ("   ", "The task needs this capability."),
        ("python_debugging", ""),
        ("python_debugging", "   "),
    ],
)
def test_capability_requirement_rejects_blank_values(
    name: str,
    reason: str,
) -> None:
    with pytest.raises(ValueError):
        CapabilityRequirement(name=name, reason=reason)
