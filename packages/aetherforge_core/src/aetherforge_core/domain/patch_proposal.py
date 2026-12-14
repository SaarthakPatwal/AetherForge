"""Domain contract for a proposed repository patch."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PatchProposal:
    """A proposed diff tied to a task and base repository revision."""

    id: UUID
    task_id: UUID
    base_revision: str
    diff: str
    summary: str

    def __post_init__(self) -> None:
        """Reject proposals without a revision, diff, or summary."""
        if not self.base_revision.strip():
            raise ValueError("Base revision must not be blank.")
        if not self.diff.strip():
            raise ValueError("Patch diff must not be blank.")
        if not self.summary.strip():
            raise ValueError("Patch summary must not be blank.")
