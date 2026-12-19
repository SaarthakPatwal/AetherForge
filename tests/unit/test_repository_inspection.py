"""Unit tests for bounded GitHub inspection and evidence generation."""

import base64
import hashlib
from uuid import uuid4

import pytest
from aetherforge_api.repository_inspection import (
    GitHubJsonTransport,
    GitHubRepositoryReader,
    RepositoryReadError,
    build_evidence_drafts,
)

_REVISION = "a" * 40
_PARSER_SHA = "b" * 40
_SECRET_SHA = "c" * 40


class FakeJsonTransport:
    """Serve a tiny API fixture without making network requests."""

    def __init__(self, *, private: bool = False) -> None:
        self.private = private
        self.requested_urls: list[str] = []
        self.parser_content = b"def parse_value(raw: str) -> str:\n    return raw.strip()\n"

    def get_json(self, url: str, *, max_bytes: int = 8 * 1024 * 1024) -> dict[str, object]:
        del max_bytes
        self.requested_urls.append(url)
        if url.endswith("/repositories/12345"):
            return {"id": 12345, "private": self.private, "full_name": "demo/parser"}
        if url.endswith("/commits/main"):
            return {"sha": _REVISION}
        if url.endswith(f"/git/trees/{_REVISION}?recursive=1"):
            return {
                "truncated": False,
                "tree": [
                    {
                        "path": "src/parser.py",
                        "mode": "100644",
                        "type": "blob",
                        "sha": _PARSER_SHA,
                        "size": len(self.parser_content),
                    },
                    {
                        "path": ".env",
                        "mode": "100644",
                        "type": "blob",
                        "sha": _SECRET_SHA,
                        "size": 12,
                    },
                    {
                        "path": "src/link.py",
                        "mode": "120000",
                        "type": "blob",
                        "sha": _SECRET_SHA,
                        "size": 12,
                    },
                ],
            }
        if url.endswith(f"/git/blobs/{_PARSER_SHA}"):
            return {
                "sha": _PARSER_SHA,
                "encoding": "base64",
                "content": base64.b64encode(self.parser_content).decode("ascii"),
            }
        if url.endswith(f"/git/blobs/{_SECRET_SHA}"):
            raise AssertionError("Secret or symlink blob must not be requested")
        raise AssertionError(f"Unexpected URL: {url}")


def test_reader_reads_pinned_source_and_skips_secret_and_symlink_paths() -> None:
    transport = FakeJsonTransport()
    snapshot = GitHubRepositoryReader(transport).inspect(
        provider_repo_id="12345",
        ref="main",
        objective="Fix parser value handling",
    )

    assert snapshot.repository_name == "demo/parser"
    assert snapshot.revision == _REVISION
    assert [file.path for file in snapshot.files] == ["src/parser.py"]
    assert snapshot.files[0].content.startswith("def parse_value")
    assert snapshot.files[0].content_hash == hashlib.sha256(transport.parser_content).hexdigest()
    assert all("/git/blobs/" + _SECRET_SHA not in url for url in transport.requested_urls)


def test_reader_rejects_private_repository_before_reading_tree() -> None:
    transport = FakeJsonTransport(private=True)

    with pytest.raises(RepositoryReadError, match="public repository"):
        GitHubRepositoryReader(transport).inspect(
            provider_repo_id="12345",
            ref="main",
            objective="Fix parser",
        )

    assert len(transport.requested_urls) == 1


def test_evidence_drafts_keep_references_and_hash_but_not_source_text() -> None:
    transport = FakeJsonTransport()
    snapshot = GitHubRepositoryReader(transport).inspect(
        provider_repo_id="12345",
        ref="main",
        objective="Fix parser value handling",
    )

    (draft,) = build_evidence_drafts(
        task_id=uuid4(),
        snapshot=snapshot,
        objective="Fix parser value handling",
    )

    assert draft.evidence.source == "src/parser.py#L1-L1"
    assert "return raw.strip()" not in draft.evidence.summary
    assert draft.content_hash == snapshot.files[0].content_hash
    assert draft.details["revision"] == _REVISION
    assert "content" not in draft.details


def test_reader_rejects_truncated_repository_tree() -> None:
    class TruncatedTreeTransport(FakeJsonTransport):
        def get_json(self, url: str, *, max_bytes: int = 8 * 1024 * 1024) -> dict[str, object]:
            if "/git/trees/" in url:
                return {"truncated": True, "tree": []}
            return super().get_json(url, max_bytes=max_bytes)

    with pytest.raises(RepositoryReadError, match="tree is too large"):
        GitHubRepositoryReader(TruncatedTreeTransport()).inspect(
            provider_repo_id="12345",
            ref="main",
            objective="Fix parser",
        )


def test_transport_rejects_urls_outside_fixed_github_host() -> None:
    with pytest.raises(RepositoryReadError, match="outside the approved host"):
        GitHubJsonTransport().get_json("https://example.com/repositories/12345")
