"""Pydantic response schemas for task and assignment inspection."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TaskAssignmentResponse(BaseModel):
    """A task assignment pinned to an agent version."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    agent_version: str
    selection_reason: str
    status: str
    assigned_at: datetime
    updated_at: datetime
    ended_at: datetime | None


class TaskResponse(BaseModel):
    """Task details, dependencies, and assignment history."""

    id: UUID
    title: str
    description: str
    required_capabilities: tuple[str, ...]
    status: str
    optional: bool
    attempt_count: int
    dependencies: tuple[UUID, ...]
    assignments: tuple[TaskAssignmentResponse, ...]
    created_at: datetime
    updated_at: datetime
