"""Domain contract for a capability needed to complete a task."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CapabilityRequirement:
    """Describes expertise required or preferred for a task."""

    name: str
    reason: str
    required: bool = True

    def __post_init__(self) -> None:
        """Reject requirements without a name or explanation."""
        if not self.name.strip():
            raise ValueError("Capability name must not be blank.")
        if not self.reason.strip():
            raise ValueError("Capability reason must not be blank.")
