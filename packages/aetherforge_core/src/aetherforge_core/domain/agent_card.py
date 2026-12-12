"""Domain contract describing an available agent."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AgentCard:
    """Identifies an agent and the capabilities and tools it offers."""

    id: UUID
    name: str
    version: str
    capabilities: tuple[str, ...]
    allowed_tools: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject incomplete or blank agent details."""
        if not self.name.strip():
            raise ValueError("Agent name must not be blank.")
        if not self.version.strip():
            raise ValueError("Agent version must not be blank.")
        if not self.capabilities:
            raise ValueError("Agent must have at least one capability.")
        if any(not capability.strip() for capability in self.capabilities):
            raise ValueError("Agent capabilities must not be blank.")
        if any(not tool.strip() for tool in self.allowed_tools):
            raise ValueError("Allowed tools must not be blank.")
