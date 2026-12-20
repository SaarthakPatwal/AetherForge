"""Unit tests for safe, bounded patch proposal input validation."""

from uuid import uuid4

import pytest
from aetherforge_api.schemas.patch_proposal import PatchProposalCreateRequest
from pydantic import ValidationError

_VALID_DIFF = """diff --git a/src/parser.py b/src/parser.py
index 1111111..2222222 100644
--- a/src/parser.py
+++ b/src/parser.py
@@ -1 +1 @@
-def parser_value(raw: str) -> str:
+def parser_value(raw: str) -> str:
    return raw.strip()
"""


def test_patch_proposal_accepts_bounded_text_change_to_repository_file() -> None:
    request = PatchProposalCreateRequest(
        task_id=uuid4(),
        base_revision="a" * 40,
        summary="Clarify parser return annotation.",
        diff=_VALID_DIFF,
    )

    assert request.diff.endswith("\n")
    assert request.summary == "Clarify parser return annotation."


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../outside.py",
        ".env",
        "src/id_rsa.py",
        ".git/config",
        "src/secrets/config.py",
        "C:/outside.py",
    ],
)
def test_patch_proposal_rejects_unsafe_paths(unsafe_path: str) -> None:
    diff = _VALID_DIFF.replace("src/parser.py", unsafe_path)

    with pytest.raises(ValidationError):
        PatchProposalCreateRequest(
            task_id=uuid4(),
            base_revision="a" * 40,
            summary="A proposed change.",
            diff=diff,
        )


def test_patch_proposal_rejects_binary_diff() -> None:
    diff = _VALID_DIFF + "GIT binary patch\n"

    with pytest.raises(ValidationError, match="text changes"):
        PatchProposalCreateRequest(
            task_id=uuid4(),
            base_revision="a" * 40,
            summary="A proposed change.",
            diff=diff,
        )


def test_patch_proposal_rejects_rename_or_path_change() -> None:
    diff = _VALID_DIFF.replace("b/src/parser.py", "b/src/renamed.py")

    with pytest.raises(ValidationError, match="modify a safe path"):
        PatchProposalCreateRequest(
            task_id=uuid4(),
            base_revision="a" * 40,
            summary="A proposed change.",
            diff=diff,
        )


def test_patch_proposal_rejects_invalid_revision() -> None:
    with pytest.raises(ValidationError):
        PatchProposalCreateRequest(
            task_id=uuid4(),
            base_revision="NOT-A-REVISION",
            summary="A proposed change.",
            diff=_VALID_DIFF,
        )


def test_patch_proposal_rejects_diff_over_size_limit() -> None:
    with pytest.raises(ValidationError):
        PatchProposalCreateRequest(
            task_id=uuid4(),
            base_revision="a" * 40,
            summary="A proposed change.",
            diff=_VALID_DIFF + ("#" * 100_000),
        )
