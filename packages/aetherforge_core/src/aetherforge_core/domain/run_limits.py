"""Domain contract for per-run execution limits."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RunLimits:
    """Caps runtime, retries, and tool calls for one run."""

    max_duration_seconds: int
    max_retries: int
    max_tool_calls: int

    def __post_init__(self) -> None:
        """Reject invalid execution limits."""
        if self.max_duration_seconds <= 0:
            raise ValueError("Maximum duration must be greater than zero.")
        if self.max_retries < 0:
            raise ValueError("Maximum retries cannot be negative.")
        if self.max_tool_calls <= 0:
            raise ValueError("Maximum tool calls must be greater than zero.")
