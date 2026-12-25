"""The hosted runner accepts only the bundled pagination fixture hash."""

import hashlib
import json
import threading
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

import pytest

from evaluation import fixed_runner
from evaluation.fixed_runner import Handler

ROOT = Path(__file__).resolve().parents[2]


def test_fixed_runner_accepts_only_known_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AETHERFORGE_FIXED_RUNNER", "1")
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    endpoint = f"http://127.0.0.1:{server.server_port}/verify/pagination"
    try:
        for source_hash in (
            "wrong",
            hashlib.sha256(
                (ROOT / "evaluation/pagination_repair/pages.py").read_bytes()
            ).hexdigest(),
        ):
            request = urllib.request.Request(
                endpoint,
                data=json.dumps({"source_hash": source_hash}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            if source_hash == "wrong":
                with pytest.raises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(request, timeout=30)
                assert error.value.code == 400
            else:
                with urllib.request.urlopen(request, timeout=30) as response:
                    report = json.load(response)
                assert report["verified"] is True
                assert report["baseline"]["exit_code"] == 1
                assert report["patched"]["exit_code"] == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_fixed_runner_rejects_changed_fixture_and_extra_commands(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    changed = tmp_path / "pages.py"
    changed.write_text("def count_pages(): return 999\n", encoding="utf-8")
    original = fixed_runner.TARGET
    monkeypatch.setattr(fixed_runner, "TARGET", changed)
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    endpoint = f"http://127.0.0.1:{server.server_port}/verify/pagination"
    try:
        for target, payload in (
            (changed, {"source_hash": fixed_runner.EXPECTED_SOURCE_HASH}),
            (
                original,
                {"source_hash": fixed_runner.EXPECTED_SOURCE_HASH, "command": "whoami"},
            ),
        ):
            monkeypatch.setattr(fixed_runner, "TARGET", target)
            request = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=5)
            assert error.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
