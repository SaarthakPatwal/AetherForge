"""Domain contract for a user-submitted engineering objective."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Objective:
    """A user's authorized repository-repair request."""

    id: UUID
    repository_id: UUID
    description: str
