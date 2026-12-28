"""Domain contract describing an available agent."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class ExecutionMode(StrEnum):
    """How an agent produces its result; shown to reviewers, never inferred from its name."""

    MODEL = "model"
    RULES = "rules"
    TOOL = "tool"


@dataclass(frozen=True, slots=True)
class AgentCard:
    """Identifies an agent and the capabilities and tools it offers."""

    id: UUID
    name: str
    version: str
    capabilities: tuple[str, ...]
    allowed_tools: tuple[str, ...] = ()
    description: str = ""
    input_kinds: tuple[str, ...] = ()
    output_kind: str = "finding"
    authorization_scopes: tuple[str, ...] = ()
    execution_mode: ExecutionMode = ExecutionMode.RULES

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
