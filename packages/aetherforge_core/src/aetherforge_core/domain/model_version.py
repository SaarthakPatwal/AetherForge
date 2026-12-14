"""Domain contract identifying a model and optional adapter version."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ModelVersion:
    """Identifies the model configuration used by an agent."""

    id: UUID
    provider: str
    model_name: str
    version: str
    adapter_id: str | None = None

    def __post_init__(self) -> None:
        """Reject incomplete model identifiers."""
        if not self.provider.strip():
            raise ValueError("Model provider must not be blank.")
        if not self.model_name.strip():
            raise ValueError("Model name must not be blank.")
        if not self.version.strip():
            raise ValueError("Model version must not be blank.")
        if self.adapter_id is not None and not self.adapter_id.strip():
            raise ValueError("Adapter ID must not be blank.")
