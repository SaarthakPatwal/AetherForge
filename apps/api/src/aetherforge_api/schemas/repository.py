"""Safe public response schema for an allowlisted repository."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class RepositoryResponse(BaseModel):
    """Repository metadata visible to the controlled local demo client."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    source_type: str
    default_ref: str
