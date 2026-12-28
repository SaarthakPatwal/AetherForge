"""Public response schema for an active agent card."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AgentCardResponse(BaseModel):
    """Agent card fields exposed by the registry read endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    version: str
    capabilities: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    description: str
    input_kinds: tuple[str, ...]
    output_kind: str
    authorization_scopes: tuple[str, ...]
    execution_mode: str
