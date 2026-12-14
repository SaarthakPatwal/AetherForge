"""Domain contract for an agent's request to use a tool."""

import json
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ToolRequest:
    """Describes a tool call without executing it."""

    id: UUID
    run_id: UUID
    task_id: UUID
    tool_name: str
    arguments_json: str

    def __post_init__(self) -> None:
        """Require a tool name and JSON object arguments."""
        if not self.tool_name.strip():
            raise ValueError("Tool name must not be blank.")

        try:
            arguments = json.loads(self.arguments_json)
        except json.JSONDecodeError as error:
            raise ValueError("Tool arguments must be valid JSON.") from error

        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object.")
