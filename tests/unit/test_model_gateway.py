"""Provider failures become one safe error, and source stays local by default."""

import json
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import httpx2 as httpx
import pytest
from aetherforge_api.model_gateway import AdapterRouter, ChatModel, build_model
from aetherforge_api.settings import Settings
from aetherforge_core.swarm.contracts import ModelUnavailable
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, SecretStr


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str


def completion(content: str | None, *, finish: str = "stop", refusal: str | None = None) -> Any:
    return {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish,
                "message": {"role": "assistant", "content": content, "refusal": refusal},
            }
        ],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
    }


def model(
    handler: Callable[[httpx.Request], httpx.Response], provider: str = "ollama"
) -> ChatModel:
    client = OpenAI(
        api_key="test-only",
        base_url="http://127.0.0.1:1/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return ChatModel(client, provider=provider, model="m", is_local=True, may_receive_source=True)


def ask(chat: ChatModel) -> str:
    return chat.complete(system="s", user="u", schema=Reply, max_tokens=50).value.answer


@pytest.mark.parametrize("provider", ["ollama", "openai", "openrouter"])
def test_valid_answer_is_parsed_and_the_request_is_bounded(provider: str) -> None:
    sent: list[dict[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=completion('{"answer":"yes"}'))

    assert ask(model(respond, provider)) == "yes"
    assert 50 in (sent[0].get("max_tokens"), sent[0].get("max_completion_tokens"))
    assert sent[0]["response_format"]["json_schema"]["strict"] is True


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(429, json={"error": {"message": "secret detail"}}),
        httpx.Response(500, text="secret detail"),
        httpx.Response(200, json=completion(None, refusal="secret detail")),
        httpx.Response(200, json=completion('{"answer":"cut', finish="length")),
        httpx.Response(200, json=completion("secret detail, not JSON")),
        httpx.Response(200, json=completion('{"answer":"x","extra":"secret detail"}')),
    ],
)
def test_every_bad_response_is_one_safe_error(response: httpx.Response) -> None:
    with pytest.raises(ModelUnavailable) as error:
        ask(model(lambda request: response))
    assert "secret detail" not in str(error.value)


def test_timeout_is_reported_as_unavailable() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ModelUnavailable, match="Timeout"):
        ask(model(slow))


def configure(**values: Any) -> Settings:
    base: dict[str, Any] = {
        "model_provider": "none",
        "model_name": "m",
        "openai_api_key": None,
        "openrouter_api_key": None,
        "allow_source_egress": False,
    }
    return Settings().model_copy(update={**base, **values})


def test_hosted_models_receive_source_only_after_explicit_permission() -> None:
    assert build_model(configure()) is None
    key = SecretStr("test-only")
    hosted = build_model(configure(model_provider="openai", openai_api_key=key))
    assert hosted is not None and not hosted.is_local and not hosted.may_receive_source
    allowed = build_model(
        configure(model_provider="openrouter", openrouter_api_key=key, allow_source_egress=True)
    )
    assert allowed is not None and allowed.may_receive_source
    local = build_model(configure(model_provider="ollama"))
    assert local is not None and local.is_local and local.may_receive_source


def test_bad_configuration_fails_early() -> None:
    for values in (
        {"model_provider": "openai"},
        {"model_provider": "ollama", "model_name": " "},
        {"model_provider": "ollama", "ollama_url": "http://models.example.com/v1"},
    ):
        with pytest.raises(ValueError):
            build_model(configure(**values))


@contextmanager
def router_service(answer: dict[str, Any]) -> Generator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            body = json.dumps(answer).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            del format, args

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def test_adapter_router_validates_the_answer_and_stays_on_this_machine() -> None:
    with router_service({"specialists": ["risk.policy"], "model_id": "lora"}) as url:
        assert AdapterRouter(url).route("signal", ("fact",)).specialists == ("risk.policy",)
    with (
        router_service({"specialists": ["risk.admin"], "model_id": "lora"}) as url,
        pytest.raises(ValueError),
    ):
        AdapterRouter(url).route("signal", ())
    with pytest.raises(ValueError, match="this machine"):
        AdapterRouter("http://router.example.com")
    assert not AdapterRouter("http://127.0.0.1:1").is_ready()
