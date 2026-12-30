"""Public schemas for agent findings, audited calls, and runtime status."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    agent_name: str
    agent_version: str
    execution_mode: str
    kind: str
    summary: str
    citations: tuple[str, ...]
    confidence: str
    data: dict[str, object]
    created_at: datetime


class AgentCallResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    agent_name: str
    kind: str
    name: str
    succeeded: bool
    duration_ms: int
    input_tokens: int
    output_tokens: int
    detail: str
    created_at: datetime


class RuntimeResponse(BaseModel):
    """What this installation is configured to use; never contains secrets."""

    model_provider: str
    model_name: str
    model_is_local: bool
    # Empty when agents search by words only.
    embedding_model: str
    source_may_leave_machine: bool
    router_configured: bool
    router_ready: bool
    repair_enabled: bool
    # True on a host where a submission starts the worker.
    worker_starts_itself: bool


class RepairCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    objective: str
    target: str
    has_recorded_fix: bool
    is_local_project: bool


class RiskCaseResponse(BaseModel):
    id: str
    title: str
    signal: str
    approved_records: int
    withheld_records: int
