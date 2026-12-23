"""Validated API response for saved test evidence."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TestExecutionResponse(BaseModel):
    __test__ = False

    model_config = ConfigDict(from_attributes=True)
    id: UUID
    run_id: UUID
    phase: str
    command_profile: str
    exit_code: int
    duration_ms: int
    output: str
    image_digest: str
    created_at: datetime
