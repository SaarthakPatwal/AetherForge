"""Validated request and response schemas for reviewable patch proposals."""

import re
from datetime import datetime
from pathlib import PurePosixPath
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

_REVISION_PATTERN = re.compile(r"^[0-9a-f]{40,64}$")
_DIFF_HEADER = re.compile(r"^diff --git a/([^\s]+) b/([^\s]+)$")
_HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@(?: .*)?$")
_EXCLUDED_DIRECTORY_PARTS = {".git", ".venv", "venv", "node_modules", "vendor"}
_EXCLUDED_FILE_NAMES = {"credentials", "id_rsa", "id_ed25519", "secrets.json"}


def validate_unified_diff(value: str) -> str:
    """Allow only bounded text modifications to ordinary repository files."""
    normalized = value.replace("\r\n", "\n").strip()
    if not normalized or "\x00" in normalized:
        raise ValueError("Patch diff must be nonblank UTF-8 text.")
    lines = normalized.splitlines()
    if not lines or not lines[0].startswith("diff --git "):
        raise ValueError("Patch diff must use a unified Git diff format.")

    index = 0
    changed_files = 0
    while index < len(lines):
        match = _DIFF_HEADER.fullmatch(lines[index])
        if match is None:
            raise ValueError("Patch diff contains an unsupported file header.")
        old_path, new_path = match.groups()
        if old_path != new_path or not _is_allowed_patch_path(old_path):
            raise ValueError("Patch diff must modify a safe path within the repository.")
        changed_files += 1
        if changed_files > 20:
            raise ValueError("Patch diff may modify at most 20 files.")

        index += 1
        if index < len(lines) and lines[index].startswith("index "):
            index += 1
        if index + 1 >= len(lines):
            raise ValueError("Patch diff is missing file change headers.")
        if lines[index] != f"--- a/{old_path}" or lines[index + 1] != f"+++ b/{new_path}":
            raise ValueError("Patch diff file headers must match the Git diff path.")
        index += 2

        has_hunk = False
        while index < len(lines) and not lines[index].startswith("diff --git "):
            line = lines[index]
            if line.startswith(("old mode ", "new mode ", "rename from ", "rename to ")):
                raise ValueError("Patch diff may not change file modes or rename files.")
            if line.startswith(("GIT binary patch", "Binary files ", "copy from ", "copy to ")):
                raise ValueError("Patch diff must contain text changes to existing files.")
            if line.startswith("@@"):
                if _HUNK_HEADER.fullmatch(line) is None:
                    raise ValueError("Patch diff contains an invalid hunk header.")
                has_hunk = True
            index += 1
        if not has_hunk:
            raise ValueError("Each changed file must contain at least one text hunk.")

    if changed_files == 0:
        raise ValueError("Patch diff must change at least one file.")
    return normalized + "\n"


def _is_allowed_patch_path(path: str) -> bool:
    """Reject absolute, traversing, generated, and likely secret file paths."""
    if not path or "\\" in path or "\x00" in path or ":" in path:
        return False
    relative = PurePosixPath(path)
    parts = path.split("/")
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in parts):
        return False
    lowered_parts = tuple(part.lower() for part in parts)
    filename = lowered_parts[-1]
    if any(part in _EXCLUDED_DIRECTORY_PARTS for part in lowered_parts):
        return False
    if any("secret" in part or "credential" in part for part in lowered_parts):
        return False
    if filename in _EXCLUDED_FILE_NAMES or filename.startswith((".env", "id_rsa", "id_ed25519")):
        return False
    return not filename.endswith((".pem", ".key", ".p12", ".pfx"))


class PatchProposalCreateRequest(BaseModel):
    """Client-supplied diff tied to a repair task and inspected revision."""

    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    base_revision: str = Field(min_length=40, max_length=64)
    summary: str = Field(min_length=1, max_length=500)
    diff: str = Field(min_length=1, max_length=100_000)

    @field_validator("base_revision")
    @classmethod
    def validate_revision(cls, value: str) -> str:
        """Require a lowercase full Git object ID."""
        if _REVISION_PATTERN.fullmatch(value) is None:
            raise ValueError("Base revision must be a lowercase Git object ID.")
        return value

    @field_validator("summary")
    @classmethod
    def normalize_summary(cls, value: str) -> str:
        """Reject whitespace-only descriptions and trim their edges."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("Patch summary must not be blank.")
        return normalized

    @field_validator("diff")
    @classmethod
    def validate_diff(cls, value: str) -> str:
        """Check basic unified-diff structure and repository path boundaries."""
        return validate_unified_diff(value)


class PatchProposalResponse(BaseModel):
    """Persisted patch proposal returned for human inspection."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    task_id: UUID
    base_revision: str
    summary: str
    diff: str
    diff_hash: str
    status: str
    created_at: datetime
