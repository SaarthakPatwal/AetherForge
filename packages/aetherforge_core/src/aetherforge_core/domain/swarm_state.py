"""Domain contract for the current state of an agent swarm."""

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from aetherforge_core.domain.run_limits import RunLimits


class SwarmStatus(StrEnum):
    """Lifecycle status of a swarm run."""

    QUEUED = "queued"
    PLANNING = "planning"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    AWAITING_REVIEW = "awaiting_review"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NEEDS_INVESTIGATION = "needs_investigation"


@dataclass(frozen=True, slots=True)
class SwarmState:
    """Tracks the current status and related records for one run."""

    run_id: UUID
    objective_id: UUID
    limits: RunLimits
    status: SwarmStatus = SwarmStatus.QUEUED
    task_ids: tuple[UUID, ...] = field(default_factory=tuple)
    assignment_ids: tuple[UUID, ...] = field(default_factory=tuple)
    result_ids: tuple[UUID, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        """Reject duplicate record references."""
        references = (
            ("Task IDs", self.task_ids),
            ("Assignment IDs", self.assignment_ids),
            ("Result IDs", self.result_ids),
        )
        for label, ids in references:
            if len(ids) != len(set(ids)):
                raise ValueError(f"{label} must not contain duplicates.")
