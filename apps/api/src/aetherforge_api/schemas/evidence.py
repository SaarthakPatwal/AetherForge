"""Pydantic response schema for safe evidence references."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class EvidenceResponse(BaseModel):
    """A source citation and concise summary without repository file contents."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    task_id: UUID
    citation_id: str | None
    kind: str
    source_ref: str
    summary: str
    content_hash: str | None
    details: dict[str, object]
    created_at: datetime
