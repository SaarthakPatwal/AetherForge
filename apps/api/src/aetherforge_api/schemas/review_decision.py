"""Validated request and response schemas for human review decisions."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReviewDecisionCreateRequest(BaseModel):
    """One human decision and concise explanation for a patch proposal."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject", "investigate"]
    comment: str = Field(min_length=1, max_length=2000)

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str) -> str:
        """Reject blank comments and normalize their surrounding whitespace."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("Review comment must not be blank.")
        return normalized


class ReviewDecisionResponse(BaseModel):
    """Stored review decision and its owner/reviewer identity."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    reviewer_id: UUID
    decision: str
    comment: str
    created_at: datetime
