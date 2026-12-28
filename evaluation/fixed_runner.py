"""HTTP boundary that verifies recorded reference fixes inside its own locked container.

A caller names a case and the hash of its recorded fix. It can never send code, so a
hosted worker without Docker access cannot use this service to execute model output.
"""

import json
import re
import subprocess
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import cast

from aetherforge_core.repair.cases import load_repair_cases, read_source, source_hash
from aetherforge_core.repair.sandbox import SandboxError, verify_patch

ROOT = Path(__file__).resolve().parent.parent
_MAX_BODY = 512


class RequestRejected(ValueError):
    """The request does not name a recorded fix."""


def verify_recorded_fix(body: bytes) -> dict[str, object]:
    """Resolve a request to a bundled diff and return its before-and-after evidence."""
    try:
        raw: object = json.loads(body)
    except ValueError:
        raise RequestRejected from None
    if not isinstance(raw, dict):
        raise RequestRejected
    request = cast(dict[str, object], raw)
    diff_hash = request.get("diff_hash")
    if request.keys() != {"case_id", "diff_hash"} or not isinstance(diff_hash, str):
        raise RequestRejected
    if re.fullmatch(r"[0-9a-f]{64}", diff_hash) is None:
        raise RequestRejected
    for case in load_repair_cases(ROOT):
        if case.id == request["case_id"] and case.reference_diff is not None:
            diff = read_source(ROOT, case.reference_diff)
            if source_hash(diff) == diff_hash:
                return asdict(verify_patch(ROOT, case, diff))
    raise RequestRejected


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path != "/health":
            self.send_error(404)
            return
        self.respond(200, {"status": "ok"})

    def do_POST(self) -> None:
        if self.path != "/verify":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= _MAX_BODY:
                raise RequestRejected
            self.respond(200, verify_recorded_fix(self.rfile.read(size)))
        except SandboxError, OSError, subprocess.SubprocessError:
            self.respond(500, {"error": "Verification failed."})
        except ValueError:
            self.respond(400, {"error": "Only recorded reference fixes can be verified."})

    def respond(self, status: int, data: dict[str, object]) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
