"""The hosted runner accepts only the bundled pagination fixture hash."""

import hashlib
import json
import threading
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

import pytest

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
