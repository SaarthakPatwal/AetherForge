"""Response schema for operational health probes."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Minimal liveness or readiness status."""

    status: Literal["ok", "ready"]
