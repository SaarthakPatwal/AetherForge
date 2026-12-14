from uuid import uuid4

import pytest
from aetherforge_core.domain.patch_proposal import PatchProposal


def test_patch_proposal_accepts_valid_values() -> None:
    proposal = PatchProposal(
        id=uuid4(),
        task_id=uuid4(),
        base_revision="abc123",
        diff="--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-old\n+new\n",
        summary="Handle the missing authentication case.",
    )

    assert proposal.base_revision == "abc123"


@pytest.mark.parametrize(
    ("base_revision", "diff", "summary"),
    [
        (" ", "--- diff ---", "Fix authentication."),
        ("abc123", " ", "Fix authentication."),
        ("abc123", "--- diff ---", " "),
    ],
)
def test_patch_proposal_rejects_blank_values(
    base_revision: str,
    diff: str,
    summary: str,
) -> None:
    with pytest.raises(ValueError):
        PatchProposal(
            id=uuid4(),
            task_id=uuid4(),
            base_revision=base_revision,
            diff=diff,
            summary=summary,
        )
