from uuid import uuid4

import pytest
from aetherforge_core.domain.evidence import Evidence


def test_evidence_accepts_valid_values() -> None:
    evidence = Evidence(
        id=uuid4(),
        task_id=uuid4(),
        kind="file_reference",
        source="src/auth.py:42",
        summary="The failing branch is in the authentication check.",
    )

    assert evidence.kind == "file_reference"


@pytest.mark.parametrize(
    ("kind", "source", "summary"),
    [
        (" ", "src/auth.py:42", "Finding"),
        ("file_reference", " ", "Finding"),
        ("file_reference", "src/auth.py:42", " "),
    ],
)
def test_evidence_rejects_blank_values(
    kind: str,
    source: str,
    summary: str,
) -> None:
    with pytest.raises(ValueError):
        Evidence(
            id=uuid4(),
            task_id=uuid4(),
            kind=kind,
            source=source,
            summary=summary,
        )
