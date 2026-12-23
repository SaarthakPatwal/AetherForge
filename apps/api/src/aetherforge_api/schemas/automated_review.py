"""Public advisory review response."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AutomatedReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    proposal_id: UUID
    reviewer_model: str
    verdict: Literal["pass", "concern"]
    summary: str
    created_at: datetime
