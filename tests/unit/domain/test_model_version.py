from uuid import uuid4

import pytest
from aetherforge_core.domain.model_version import ModelVersion


def test_model_version_accepts_valid_values() -> None:
    model = ModelVersion(
        id=uuid4(),
        provider="provider-name",
        model_name="coding-model",
        version="2026-12",
        adapter_id="repair-adapter-v1",
    )

    assert model.model_name == "coding-model"


@pytest.mark.parametrize(
    ("provider", "model_name", "version", "adapter_id"),
    [
        (" ", "coding-model", "2026-12", None),
        ("provider-name", " ", "2026-12", None),
        ("provider-name", "coding-model", " ", None),
        ("provider-name", "coding-model", "2026-12", " "),
    ],
)
def test_model_version_rejects_blank_identifiers(
    provider: str,
    model_name: str,
    version: str,
    adapter_id: str | None,
) -> None:
    with pytest.raises(ValueError):
        ModelVersion(
            id=uuid4(),
            provider=provider,
            model_name=model_name,
            version=version,
            adapter_id=adapter_id,
        )
