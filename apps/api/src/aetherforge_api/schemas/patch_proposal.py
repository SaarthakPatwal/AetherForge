"""Response schema for reviewable, unapplied patch proposals."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PatchProposalResponse(BaseModel):
    """Persisted patch proposal returned for human inspection."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    task_id: UUID
    base_revision: str
    summary: str
    diff: str
    diff_hash: str
    status: str
    created_at: datetime
