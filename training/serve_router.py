"""Serve the packaged adapter to the AetherForge worker, on this machine only.

The service proposes specialists. The coordinator validates the proposal, and the registry
still decides which agents may run, so the adapter has no authority of its own.
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from training.router_model import ADAPTER_PATH, RouterModel
from training.routing_task import parse_answer

_MAX_BODY = 16_384


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    signal: str = Field(min_length=1, max_length=2000)
    statements: list[str] = Field(max_length=30)


def make_handler(model: RouterModel, model_id: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.reply(200 if self.path == "/health" else 404, {"model_id": model_id})

        def do_POST(self) -> None:
            if self.path != "/route":
                self.reply(404, {"error": "Not found."})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= _MAX_BODY:
                    raise ValueError
                request = RouteRequest.model_validate_json(self.rfile.read(size))
                answer = parse_answer(model.answer(request.signal, request.statements))
            except ValueError:  # includes pydantic validation errors
                self.reply(400, {"error": "Invalid routing request."})
                return
            if answer is None:
                self.reply(422, {"error": "The adapter gave no valid answer."})
                return
            self.reply(200, {"specialists": answer.specialists, "model_id": model_id})

        def reply(self, status: int, data: dict) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8011)
    parser.add_argument("--adapter-dir", type=Path, default=ADAPTER_PATH)
    args = parser.parse_args()
    manifest = json.loads((args.adapter_dir / "run_manifest.json").read_text(encoding="utf-8"))
    model_id = f"routing-lora@{manifest['adapter_weights_sha256'][:12]}"
    model = RouterModel(args.adapter_dir)
    print(f"Serving {model_id} on http://127.0.0.1:{args.port} ({model.device})", flush=True)
    HTTPServer(("127.0.0.1", args.port), make_handler(model, model_id)).serve_forever()


if __name__ == "__main__":
    main()
