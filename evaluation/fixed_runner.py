"""Minimal HTTP boundary for the bundled pagination verifier only."""

import hashlib
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "evaluation/pagination_repair/pages.py"
EXPECTED_SOURCE_HASH = "72c8862250d7594c531bdba3ae9148216b7db9f7fd6aa8f5a618eaea3e86bd6e"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path != "/health":
            self.send_error(404)
            return
        self.respond(200, {"status": "ok"})

    def do_POST(self) -> None:
        if self.path != "/verify/pagination":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 256:
                raise ValueError("Invalid request length.")
            request = json.loads(self.rfile.read(size))
            actual_hash = hashlib.sha256(TARGET.read_bytes()).hexdigest()
            if actual_hash != EXPECTED_SOURCE_HASH or request != {
                "source_hash": EXPECTED_SOURCE_HASH
            }:
                raise ValueError("Inspected source did not match the fixed fixture.")
        except ValueError, OSError, json.JSONDecodeError:
            self.respond(400, {"error": "Invalid fixed-fixture request."})
            return
        try:
            result = subprocess.run(
                [sys.executable, str(ROOT / "evaluation/verify_pagination_repair.py")],
                cwd=ROOT,
                capture_output=True,
                timeout=90,
                check=True,
            )
            self.respond(200, json.loads(result.stdout))
        except subprocess.SubprocessError, ValueError:
            self.respond(500, {"error": "Fixed-fixture verification failed."})

    def respond(self, status: int, data: dict[str, object]) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
