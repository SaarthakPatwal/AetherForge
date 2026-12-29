"""Public schemas for agent cards and for the agents people create."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class OwnAgentRequest(BaseModel):
    """What a person writes to create or change an agent."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=3, max_length=40)
    description: str = Field(min_length=5, max_length=160)
    instructions: str = Field(min_length=20, max_length=2_000)
    may_search: bool = False

    @field_validator("name", "description")
    @classmethod
    def single_line(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Use one line of plain text.")
        return value


class OwnAgentResponse(BaseModel):
    id: UUID
    name: str
    version: str
    description: str
    instructions: str
    may_search: bool
