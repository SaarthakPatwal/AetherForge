"""Unit tests for the structural checks applied to every stored diff."""

import pytest
from aetherforge_api.patch_validation import validate_unified_diff

_VALID_DIFF = """diff --git a/src/parser.py b/src/parser.py
index 1111111..2222222 100644
--- a/src/parser.py
+++ b/src/parser.py
@@ -1 +1 @@
-def parser_value(raw: str) -> str:
+def parser_value(raw: str) -> str:
    return raw.strip()
"""


def test_patch_validation_accepts_a_bounded_text_change() -> None:
    assert validate_unified_diff(_VALID_DIFF).endswith("\n")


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

    with pytest.raises(ValueError):
        validate_unified_diff(diff)


def test_patch_proposal_rejects_binary_diff() -> None:
    diff = _VALID_DIFF + "GIT binary patch\n"

    with pytest.raises(ValueError, match="text changes"):
        validate_unified_diff(diff)


def test_patch_proposal_rejects_rename_or_path_change() -> None:
    diff = _VALID_DIFF.replace("b/src/parser.py", "b/src/renamed.py")

    with pytest.raises(ValueError, match="modify a safe path"):
        validate_unified_diff(diff)


def test_patch_proposal_rejects_diff_over_size_limit() -> None:
    with pytest.raises(ValueError):
        validate_unified_diff(_VALID_DIFF + ("#" * 100_000))
