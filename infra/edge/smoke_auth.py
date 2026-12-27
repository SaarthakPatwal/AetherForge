"""Explicit local Caddy/TLS/auth smoke test with disposable credentials."""

import base64
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from socket import AF_INET, SOCK_STREAM, socket
from uuid import uuid4

CADDY_IMAGE = (
    "caddy:2.10.2-alpine@sha256:4c6e91c6ed0e2fa03efd5b44747b625fec79bc9cd06ac5235a779726618e530d"
)
PYTHON_IMAGE = (
    "python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76"
)
DUMMY_PASSWORD = "local-smoke-only-password"
ROOT = Path(__file__).resolve().parents[2]
BACKEND = """from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"authorization={self.headers.get('Authorization', 'none')}".encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
"""


def run(*args: str) -> str:
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT).strip()


def available_port() -> int:
    with socket(AF_INET, SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(url: str, credentials: str | None) -> tuple[int, str]:
    headers: dict[str, str] = {}
    if credentials is not None:
        encoded = base64.b64encode(credentials.encode()).decode()
        headers["Authorization"] = f"Basic {encoded}"
    # The local Caddy certificate is intentionally untrusted by this test process.
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=headers), context=context, timeout=3
        ) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def main() -> None:
    suffix = uuid4().hex[:10]
    network = f"aetherforge-edge-{suffix}"
    backend = f"aetherforge-backend-{suffix}"
    edge = f"aetherforge-caddy-{suffix}"
    port = available_port()
    with tempfile.TemporaryDirectory(prefix="aetherforge-edge-") as temporary:
        folder = Path(temporary)
        script = folder / "backend.py"
        script.write_text(BACKEND, encoding="utf-8")
        hash_value = run(
            "docker",
            "run",
            "--rm",
            CADDY_IMAGE,
            "caddy",
            "hash-password",
            "--plaintext",
            DUMMY_PASSWORD,
        )
        auth = folder / "auth.caddy"
        auth.write_text(f"basic_auth {{\n\ttestuser {hash_value}\n}}\n", encoding="utf-8")
        caddyfile = ROOT / "infra/edge/Caddyfile"
        run("docker", "network", "create", network)
        try:
            run(
                "docker",
                "run",
                "-d",
                "--name",
                backend,
                "--network",
                network,
                "--network-alias",
                "api",
                "--mount",
                f"type=bind,source={script},target=/tmp/backend.py,readonly",
                PYTHON_IMAGE,
                "python",
                "/tmp/backend.py",
            )
            run(
                "docker",
                "run",
                "-d",
                "--name",
                edge,
                "--network",
                network,
                "-p",
                f"127.0.0.1:{port}:443",
                "-e",
                "AETHERFORGE_PUBLIC_DOMAIN=localhost",
                "--mount",
                f"type=bind,source={caddyfile},target=/etc/caddy/Caddyfile,readonly",
                "--mount",
                f"type=bind,source={auth},target=/run/secrets/edge_auth,readonly",
                CADDY_IMAGE,
            )
            url = f"https://localhost:{port}/risk-demo/"
            for _ in range(30):
                try:
                    status, _ = request(url, None)
                    if status == 401:
                        break
                except OSError, TimeoutError:
                    time.sleep(0.5)
            else:
                raise RuntimeError("Caddy did not start with an authentication challenge.")
            wrong, _ = request(url, "testuser:wrong")
            accepted, body = request(url, f"testuser:{DUMMY_PASSWORD}")
            if wrong != 401 or accepted != 200 or body != "authorization=none":
                raise RuntimeError(
                    "Authentication boundary failed: "
                    f"wrong={wrong}, accepted={accepted}, body={body!r}"
                )
            print(
                "Local TLS edge smoke passed: 401 anonymous/wrong, "
                "200 correct, Authorization stripped."
            )
        finally:
            subprocess.run(["docker", "rm", "-f", edge, backend], capture_output=True, check=False)
            subprocess.run(["docker", "network", "rm", network], capture_output=True, check=False)


if __name__ == "__main__":
    main()
