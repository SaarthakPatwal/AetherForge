"""Domain contract for the outcome of a tool request."""

import json
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Records a tool call's success or failure and its output."""

    request_id: UUID
    succeeded: bool
    output_json: str
    error: str | None = None

    def __post_init__(self) -> None:
        """Require valid JSON output and consistent error details."""
        try:
            json.loads(self.output_json)
        except json.JSONDecodeError as error:
            raise ValueError("Tool output must be valid JSON.") from error

        if self.succeeded and self.error is not None:
            raise ValueError("Successful tool results cannot include an error.")
        if not self.succeeded and (self.error is None or not self.error.strip()):
            raise ValueError("Failed tool results must include an error.")
