"""Bounded, read-only inspection of approved public GitHub repositories."""

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from http.client import HTTPMessage
from pathlib import Path, PurePosixPath
from typing import IO, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    OpenerDirector,
    Request,
    build_opener,
)
from uuid import UUID, uuid4

from aetherforge_core.domain.evidence import Evidence
from aetherforge_core.repair.cases import RepairCase, read_source, source_hash

BUNDLED_REPOSITORY_ID = "0"
_API_ROOT = "https://api.github.com"
_API_VERSION = "2022-11-28"
_MAX_JSON_BYTES = 8 * 1024 * 1024
_MAX_TREE_ENTRIES = 20_000
_MAX_FILE_BYTES = 256 * 1024
_MAX_TOTAL_SOURCE_BYTES = 2 * 1024 * 1024
_MAX_SOURCE_FILES = 12
_MAX_EVIDENCE_RECORDS = 12
_SHA_PATTERN = re.compile(r"^[0-9a-f]{40,64}$")
_REPOSITORY_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_SUPPORTED_SUFFIXES = {".py", ".toml", ".md", ".rst", ".yaml", ".yml", ".cfg", ".ini"}
_EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    ".tox",
    "__pycache__",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "coverage",
}
_EXCLUDED_FILE_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "credentials",
    "secrets.json",
}
_STOP_WORDS = {
    "about",
    "after",
    "before",
    "from",
    "have",
    "into",
    "make",
    "that",
    "this",
    "with",
    "when",
    "where",
}


class RepositoryReadError(RuntimeError):
    """A safe, user-displayable repository inspection failure."""


class JsonTransport(Protocol):
    """Retrieve bounded JSON responses from the fixed GitHub API host."""

    def get_json(self, url: str, *, max_bytes: int = _MAX_JSON_BYTES) -> dict[str, object]:
        """Return one JSON object from the provider."""
        ...


class RepositoryReader(Protocol):
    """Read bounded text files from an allowlisted repository revision."""

    def inspect(
        self,
        *,
        provider_repo_id: str,
        ref: str,
        objective: str,
        required_path: str | None = None,
    ) -> RepositorySnapshot:
        """Return a pinned snapshot without executing or persisting source text."""
        ...


@dataclass(frozen=True, slots=True)
class RepositoryFile:
    """One UTF-8 source file held briefly in memory for read-only analysis."""

    path: str
    blob_sha: str
    content_hash: str
    content: str


@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    """A bounded set of files pinned to one immutable provider revision."""

    repository_name: str
    revision: str
    ref: str
    tree_entry_count: int
    files: tuple[RepositoryFile, ...]


@dataclass(frozen=True, slots=True)
class EvidenceDraft:
    """Evidence metadata; source text itself is deliberately excluded."""

    evidence: Evidence
    content_hash: str | None
    details: dict[str, object]


class _GitHubRedirectHandler(HTTPRedirectHandler):
    """Reject redirects away from GitHub's HTTPS API origin."""

    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        """Follow only HTTPS redirects back to api.github.com."""
        parsed = urlsplit(newurl)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "api.github.com"
            or parsed.username is not None
            or parsed.port not in (None, 443)
        ):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GitHubJsonTransport:
    """Small standard-library HTTP client with fixed-host and size limits."""

    def __init__(self, opener: OpenerDirector | None = None) -> None:
        self._opener = opener or build_opener(_GitHubRedirectHandler())

    def get_json(self, url: str, *, max_bytes: int = _MAX_JSON_BYTES) -> dict[str, object]:
        """Fetch a bounded JSON body from GitHub without exposing provider errors."""
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "api.github.com"
            or parsed.username is not None
            or parsed.port not in (None, 443)
        ):
            raise RepositoryReadError("Repository provider URL is outside the approved host.")
        request = Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "AetherForge-ReadOnly-Inspector",
                "X-GitHub-Api-Version": _API_VERSION,
            },
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=10) as response:
                payload = response.read(max_bytes + 1)
        except HTTPError, URLError, TimeoutError, OSError:
            raise RepositoryReadError("The approved repository could not be read.") from None
        if len(payload) > max_bytes:
            raise RepositoryReadError("Repository provider response exceeded the read limit.")
        try:
            decoded = json.loads(payload)
        except UnicodeDecodeError, json.JSONDecodeError:
            raise RepositoryReadError("Repository provider returned invalid metadata.") from None
        if not isinstance(decoded, dict):
            raise RepositoryReadError("Repository provider returned invalid metadata.")
        decoded_object = cast(dict[object, object], decoded)
        if any(not isinstance(key, str) for key in decoded_object):
            raise RepositoryReadError("Repository provider returned invalid metadata.")
        return cast(dict[str, object], decoded_object)


class GitHubRepositoryReader:
    """Resolve an allowlisted numeric GitHub ID and read selected text blobs."""

    def __init__(self, transport: JsonTransport | None = None) -> None:
        self._transport = transport or GitHubJsonTransport()

    def inspect(
        self,
        *,
        provider_repo_id: str,
        ref: str,
        objective: str,
        required_path: str | None = None,
    ) -> RepositorySnapshot:
        """Read a small, relevant file set at a resolved immutable commit SHA."""
        if not provider_repo_id.isdecimal() or not ref.strip():
            raise RepositoryReadError("Repository identity or revision is invalid.")

        repository = self._transport.get_json(f"{_API_ROOT}/repositories/{provider_repo_id}")
        if repository.get("id") != int(provider_repo_id) or repository.get("private") is not False:
            raise RepositoryReadError("Only the allowlisted public repository can be inspected.")
        repository_name = repository.get("full_name")
        if not isinstance(repository_name, str) or not _REPOSITORY_NAME_PATTERN.fullmatch(
            repository_name
        ):
            raise RepositoryReadError("Repository provider returned invalid identity metadata.")
        owner, name = repository_name.split("/", maxsplit=1)
        base_url = f"{_API_ROOT}/repos/{quote(owner, safe='')}/{quote(name, safe='')}"

        commit = self._transport.get_json(f"{base_url}/commits/{quote(ref.strip(), safe='')}")
        revision = commit.get("sha")
        if not isinstance(revision, str) or not _SHA_PATTERN.fullmatch(revision):
            raise RepositoryReadError("Repository provider returned an invalid revision.")

        tree_payload = self._transport.get_json(f"{base_url}/git/trees/{revision}?recursive=1")
        tree_value = tree_payload.get("tree")
        if tree_payload.get("truncated") is True:
            raise RepositoryReadError("Repository tree is too large for the inspection limit.")
        if not isinstance(tree_value, list):
            raise RepositoryReadError("Repository tree is invalid or exceeds the inspection limit.")
        tree_entries = cast(list[object], tree_value)
        if len(tree_entries) > _MAX_TREE_ENTRIES:
            raise RepositoryReadError("Repository tree is invalid or exceeds the inspection limit.")

        candidates = self._select_files(tree_entries, objective, required_path)
        files: list[RepositoryFile] = []
        total_bytes = 0
        for entry in candidates:
            entry_path = entry.get("path")
            blob_sha = entry.get("sha")
            size = entry.get("size")
            if not isinstance(entry_path, str):
                continue
            if not isinstance(blob_sha, str) or not _SHA_PATTERN.fullmatch(blob_sha):
                continue
            if not isinstance(size, int) or size < 0 or size > _MAX_FILE_BYTES:
                continue
            blob = self._transport.get_json(
                f"{base_url}/git/blobs/{blob_sha}",
                max_bytes=_MAX_FILE_BYTES * 2,
            )
            text = blob.get("content")
            encoding = blob.get("encoding")
            returned_sha = blob.get("sha")
            if not isinstance(text, str) or encoding != "base64" or returned_sha != blob_sha:
                continue
            try:
                raw = base64.b64decode("".join(text.split()), validate=True)
                decoded_text = raw.decode("utf-8")
            except ValueError, UnicodeDecodeError:
                continue
            if len(raw) != size or len(raw) > _MAX_FILE_BYTES or b"\x00" in raw:
                continue
            if total_bytes + len(raw) > _MAX_TOTAL_SOURCE_BYTES:
                break
            total_bytes += len(raw)
            files.append(
                RepositoryFile(
                    path=entry_path,
                    blob_sha=blob_sha,
                    content_hash=hashlib.sha256(raw).hexdigest(),
                    content=decoded_text,
                )
            )

        return RepositorySnapshot(
            repository_name=repository_name,
            revision=revision,
            ref=ref.strip(),
            tree_entry_count=len(tree_entries),
            files=tuple(files),
        )

    def _select_files(
        self,
        tree_value: list[object],
        objective: str,
        required_path: str | None = None,
    ) -> list[dict[str, object]]:
        """Rank source/config/documentation paths while excluding secret-like files."""
        keywords = _objective_keywords(objective)
        ranked: list[tuple[int, str, dict[str, object]]] = []
        for raw_entry in tree_value:
            if not isinstance(raw_entry, dict):
                continue
            entry = cast(dict[str, object], raw_entry)
            path = entry.get("path")
            if not isinstance(path, str) or not _is_inspectable_path(path):
                continue
            if entry.get("type") != "blob" or entry.get("mode") == "120000":
                continue
            suffix = PurePosixPath(path).suffix.lower()
            if suffix not in _SUPPORTED_SUFFIXES:
                continue
            normalized = path.lower()
            score = sum(3 for word in keywords if word in normalized)
            if suffix == ".py":
                score += 4
            if PurePosixPath(path).name.lower() in {"readme.md", "pyproject.toml"}:
                score += 5
            if path == required_path:
                score += 1000
            ranked.append((score, path, entry))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return [entry for _, _, entry in ranked[:_MAX_SOURCE_FILES]]


class BundledRepositoryReader:
    """Read the approved case targets shipped with AetherForge, without a network."""

    def __init__(self, root: Path, cases: tuple[RepairCase, ...]) -> None:
        self._root = root
        self._cases = cases

    def inspect(
        self,
        *,
        provider_repo_id: str,
        ref: str,
        objective: str,
        required_path: str | None = None,
    ) -> RepositorySnapshot:
        """Return only target files; held-out checks and recorded fixes are never read."""
        del objective, required_path
        if provider_repo_id != BUNDLED_REPOSITORY_ID:
            raise RepositoryReadError("Unknown bundled repository.")
        files: list[RepositoryFile] = []
        for case in self._cases:
            content = read_source(self._root, case.target)
            digest = source_hash(content)
            files.append(RepositoryFile(case.target, digest, digest, content))
        # A content hash plays the role of an immutable commit for bundled files.
        revision = source_hash("\n".join(f"{item.path} {item.content_hash}" for item in files))
        return RepositorySnapshot(
            "aetherforge/bundled-cases", revision, ref, len(files), tuple(files)
        )


def build_evidence_drafts(
    *,
    task_id: UUID,
    snapshot: RepositorySnapshot,
    objective: str,
) -> tuple[EvidenceDraft, ...]:
    """Create path/line/hash evidence without retaining repository source text."""
    keywords = _objective_keywords(objective)
    drafts: list[EvidenceDraft] = []
    for source_file in snapshot.files[:_MAX_EVIDENCE_RECORDS]:
        matched_lines = [
            index
            for index, line in enumerate(source_file.content.splitlines(), start=1)
            if any(keyword in line.lower() for keyword in keywords)
        ][:8]
        if matched_lines:
            source_ref = f"{source_file.path}#L{matched_lines[0]}-L{matched_lines[-1]}"
            summary = (
                f"Read-only inspection found {len(matched_lines)} objective-related line "
                f"references in a {len(source_file.content.splitlines())}-line file."
            )
        else:
            source_ref = source_file.path
            summary = "Read-only inspection retained this file as bounded structural context."
        drafts.append(
            EvidenceDraft(
                evidence=Evidence(
                    id=uuid4(),
                    task_id=task_id,
                    kind="source_reference",
                    source=source_ref,
                    summary=summary,
                ),
                content_hash=source_file.content_hash,
                details={
                    "path": source_file.path,
                    "line_numbers": matched_lines,
                    "revision": snapshot.revision,
                },
            )
        )

    if not drafts:
        drafts.append(
            EvidenceDraft(
                evidence=Evidence(
                    id=uuid4(),
                    task_id=task_id,
                    kind="repository_tree",
                    source=f"{snapshot.repository_name}@{snapshot.revision}",
                    summary=(
                        "The repository tree was inspected, but no supported text files "
                        "were within the configured read limits."
                    ),
                ),
                content_hash=None,
                details={
                    "tree_entry_count": snapshot.tree_entry_count,
                    "revision": snapshot.revision,
                },
            )
        )
    return tuple(drafts)


def _objective_keywords(objective: str) -> tuple[str, ...]:
    """Extract modest search terms without persisting or echoing objective text."""
    words = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{3,}", objective.lower())
    return tuple(sorted({word for word in words if word not in _STOP_WORDS}))


def _is_inspectable_path(path: str) -> bool:
    """Reject traversal, secret-like paths, and generated/vendor directories."""
    if not path or "\\" in path or "\x00" in path:
        return False
    relative = PurePosixPath(path)
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        return False
    lowered_parts = tuple(part.lower() for part in relative.parts)
    if any(part in _EXCLUDED_DIRECTORIES for part in lowered_parts):
        return False
    filename = lowered_parts[-1]
    if filename in _EXCLUDED_FILE_NAMES or filename.startswith(".env"):
        return False
    if filename.endswith((".pem", ".key", ".p12", ".pfx", ".lock")):
        return False
    if any("secret" in part or "credential" in part for part in lowered_parts):
        return False
    return True
