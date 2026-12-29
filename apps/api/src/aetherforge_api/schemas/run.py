"""Pydantic request and response schemas for persisted runs of either workflow."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aetherforge_api.own_agents import MAX_PER_RUN


class RunLimitsRequest(BaseModel):
    """Public limits accepted for one bounded run."""

    model_config = ConfigDict(extra="forbid")

    max_duration_seconds: int = Field(gt=0, le=3600)
    max_retries: int = Field(ge=0, le=5)
    max_tool_calls: int = Field(gt=0, le=100)


class RunCreateRequest(BaseModel):
    """Client-supplied data for starting a repair run."""

    model_config = ConfigDict(extra="forbid")

    repository_id: UUID
    objective: str = Field(min_length=1, max_length=10_000)
    limits: RunLimitsRequest
    case_id: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("objective")
    @classmethod
    def normalize_objective(cls, value: str) -> str:
        """Reject blank objectives and normalize surrounding whitespace."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("Objective must not be blank.")
        return normalized


class RiskRunCreateRequest(BaseModel):
    """Start a fictional investigation; callers choose a case but cannot add evidence."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1, max_length=64)
    limits: RunLimitsRequest
    simulate_failure: str | None = Field(default=None, max_length=64)


class QuestionRunCreateRequest(BaseModel):
    """Ask the swarm about a public GitHub repository."""

    model_config = ConfigDict(extra="forbid")

    repository_url: str = Field(min_length=1, max_length=200)
    question: str = Field(min_length=10, max_length=4_000)
    limits: RunLimitsRequest
    # Agents the person created that should join this team.
    agent_ids: list[UUID] = Field(default_factory=list[UUID], max_length=MAX_PER_RUN)

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 10:
            raise ValueError("Ask a question of at least 10 characters.")
        return normalized


class RunResponse(BaseModel):
    """Safe run state returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    objective_id: UUID
    workflow: str
    repository_id: UUID | None
    parent_run_id: UUID | None
    options: dict[str, object]
    report: dict[str, object] | None
    objective: str
    status: str
    max_duration_seconds: int
    max_retries: int
    max_tool_calls: int
    base_revision: str | None
    created_at: datetime
    updated_at: datetime
    ended_at: datetime | None


class RunEventResponse(BaseModel):
    """Concise event details returned for an owned run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    sequence: int
    event_type: str
    summary: str
    occurred_at: datetime
