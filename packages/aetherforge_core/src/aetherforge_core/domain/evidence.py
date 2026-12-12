"""Domain contract for evidence supporting an agent finding."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Evidence:
    """References a source that supports or challenges a finding."""

    id: UUID
    task_id: UUID
    kind: str
    source: str
    summary: str

    def __post_init__(self) -> None:
        """Reject evidence without a kind, source, or summary."""
        if not self.kind.strip():
            raise ValueError("Evidence kind must not be blank.")
        if not self.source.strip():
            raise ValueError("Evidence source must not be blank.")
        if not self.summary.strip():
            raise ValueError("Evidence summary must not be blank.")
