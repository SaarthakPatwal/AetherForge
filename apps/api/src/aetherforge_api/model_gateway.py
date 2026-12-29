"""One bounded, schema-validated gateway for local and hosted language models.

Groq, OpenAI, OpenRouter, and Ollama all speak the same chat-completions protocol, so
agents depend on this gateway instead of on a provider.
"""

import json
import urllib.request
from typing import Any, ClassVar, Self, cast
from urllib.parse import urlsplit

from aetherforge_core.risk.routing import RoutingDecision
from aetherforge_core.swarm.contracts import ModelReply, ModelUnavailable
from openai import OpenAI, OpenAIError, RateLimitError
from openai.types.chat import ChatCompletion
from pydantic import BaseModel, ConfigDict, Field, model_validator

from aetherforge_api.settings import Settings

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}
# Reasoning models spend part of the completion budget before they answer.
_REASONING_HEADROOM = 1500
# Keywords a strict decoder may refuse. Pydantic still enforces them on the answer.
_LIMIT_KEYWORDS = (
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
    "pattern",
)


def strict_schema(node: Any) -> Any:
    """Restate a JSON schema for strict decoding, keeping its limits as written hints."""
    if isinstance(node, list):
        return [strict_schema(item) for item in cast(list[Any], node)]
    if not isinstance(node, dict):
        return node
    source = cast(dict[str, Any], node)
    result: dict[str, Any] = {}
    limits: list[str] = []
    for key, value in source.items():
        if key in {"properties", "$defs"}:
            # These keys hold names, so a field called "pattern" must survive.
            result[key] = {name: strict_schema(item) for name, item in value.items()}
        elif key in _LIMIT_KEYWORDS:
            limits.append(f"{key} {value}")
        elif key != "default":
            result[key] = strict_schema(value)
    if "properties" in result:
        result["required"] = list(result["properties"])
        result["additionalProperties"] = False
    if limits:
        hint = "Limits: " + ", ".join(limits) + "."
        result["description"] = f"{result.get('description', '')} {hint}".strip()
    return result


class ToolTurn(BaseModel):
    """One tool call chosen by the model.

    A subclass lists the tools on offer. Models that are trained to call tools answer far
    more reliably this way than with a JSON answer schema.
    """

    tools: ClassVar[tuple[dict[str, Any], ...]] = ()
    tool: str
    arguments: dict[str, Any]

    @model_validator(mode="after")
    def drop_copied_instructions(self) -> Self:
        """Small models sometimes copy an argument's description instead of filling it in."""
        for tool in self.tools:
            if tool["function"]["name"] != self.tool:
                continue
            for name, rule in tool["function"]["parameters"]["properties"].items():
                given, asked = self.arguments.get(name), rule.get("description")
                if asked and isinstance(given, str) and _plain(given) == _plain(asked):
                    # An empty required answer is refused by the agent and asked for again.
                    self.arguments[name] = ""
        return self


def _plain(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .\"'")


def function_tool(name: str, description: str, **properties: dict[str, Any]) -> dict[str, Any]:
    """Describe one tool; every argument is required."""
    parameters = {"type": "object", "properties": properties, "required": list(properties)}
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


def is_loopback(url: str) -> bool:
    """True only for an address on this machine."""
    return urlsplit(url).hostname in _LOOPBACK


class ChatModel:
    """A configured model that answers only in the caller's schema."""

    def __init__(
        self,
        client: OpenAI,
        *,
        provider: str,
        model: str,
        is_local: bool,
        may_receive_source: bool,
    ) -> None:
        self._client = client
        self._provider = provider
        self._model = model
        self.is_local = is_local
        self.may_receive_source = may_receive_source
        self.rate_limited = False

    @property
    def model_id(self) -> str:
        return f"{self._provider}/{self._model}"

    def complete[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], max_tokens: int, variation: int = 0
    ) -> ModelReply[T]:
        """Return a validated answer or raise ``ModelUnavailable`` with a safe reason."""
        options: dict[str, Any] = {}
        answer_schema = schema.model_json_schema()
        # A fixed seed at temperature 0 would repeat a failed answer on every retry.
        sampling: dict[str, Any] = {"temperature": 0.7 if variation else 0, "seed": 7 + variation}
        if self._provider == "groq":
            answer_schema = strict_schema(answer_schema)
            options = {"max_completion_tokens": max_tokens, **sampling}
            if "gpt-oss" in self._model:
                options["max_completion_tokens"] = max_tokens + _REASONING_HEADROOM
                options["reasoning_effort"] = "low"
                options["extra_body"] = {"include_reasoning": False}
        elif self._provider == "openai":
            options = {"max_completion_tokens": max_tokens, "store": False}
        elif self._provider == "openrouter":
            options = {
                "max_tokens": max_tokens,
                "extra_body": {"provider": {"require_parameters": True}},
            }
        else:
            options = {"max_tokens": max_tokens, **sampling}
        offered = schema.tools if issubclass(schema, ToolTurn) else ()
        if offered:
            options.update(tools=list(offered), tool_choice="required")
        else:
            options["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "strict": True, "schema": answer_schema},
            }
        # The SDK overloads cannot describe provider-specific options.
        create = cast(Any, self._client.chat.completions.create)
        try:
            completion = create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                **options,
            )
        except RateLimitError:
            self.rate_limited = True
            raise ModelUnavailable("The provider's request limit is used up.") from None
        except OpenAIError as error:
            # Covers timeouts, rate limits, and connection failures without leaking bodies.
            raise ModelUnavailable(f"Provider error: {type(error).__name__}.") from None
        response = cast(ChatCompletion, completion)
        expected = {"stop", "tool_calls"} if offered else {"stop"}
        if len(response.choices) != 1 or response.choices[0].finish_reason not in expected:
            raise ModelUnavailable("The model response was incomplete.")
        message = response.choices[0].message
        try:
            if offered:
                value = _tool_call(schema, message)
            elif message.refusal or not message.content:
                raise ModelUnavailable("The model refused or returned nothing.")
            else:
                value = schema.model_validate_json(message.content)
        except ValueError:
            raise ModelUnavailable("The model answer did not match its schema.") from None
        usage = response.usage
        return ModelReply(
            value=value,
            model_id=self.model_id,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
        )


class OllamaModel:
    """A local model reached through Ollama's own API.

    Unlike its OpenAI-compatible endpoint, this one accepts a context size and forces the
    reply to match a JSON schema while it is being written, tool choices included.
    """

    is_local = True
    may_receive_source = True

    def __init__(
        self, base_url: str, model: str, *, context: int = 8192, timeout: float = 150.0
    ) -> None:
        if not is_loopback(base_url):
            raise ValueError("AETHERFORGE_OLLAMA_URL must point to this machine.")
        self._url = base_url.rstrip("/").removesuffix("/v1") + "/api/chat"
        self._model = model
        self._context = context
        self._timeout = timeout

    @property
    def model_id(self) -> str:
        return f"ollama/{self._model}"

    def complete[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], max_tokens: int, variation: int = 0
    ) -> ModelReply[T]:
        offered = schema.tools if issubclass(schema, ToolTurn) else ()
        if offered:
            system = f"{system}\n\n{_describe_tools(offered)}"
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "format": _tool_format(offered) if offered else schema.model_json_schema(),
            "options": {
                "num_ctx": self._context,
                "num_predict": max_tokens,
                "temperature": 0.7 if variation else 0,
                "seed": 7 + variation,
            },
        }
        request = urllib.request.Request(
            self._url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                answer = json.loads(response.read(1_000_000))
        except (OSError, ValueError) as error:
            raise ModelUnavailable(f"Provider error: {type(error).__name__}.") from None
        if answer.get("done_reason") != "stop":
            raise ModelUnavailable("The model response was incomplete.")
        try:
            content = str(answer["message"]["content"])
            value = schema.model_validate_json(content)
        except KeyError, TypeError, ValueError:
            raise ModelUnavailable("The model answer did not match its schema.") from None
        if isinstance(value, ToolTurn) and value.tool not in _tool_names(offered):
            raise ModelUnavailable("The model called a tool that was not offered.")
        return ModelReply(
            value=value,
            model_id=self.model_id,
            input_tokens=int(answer.get("prompt_eval_count", 0)),
            output_tokens=int(answer.get("eval_count", 0)),
        )


def _tool_names(tools: tuple[dict[str, Any], ...]) -> set[str]:
    return {tool["function"]["name"] for tool in tools}


def _tool_format(tools: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    """One JSON shape per tool, so arguments cannot belong to the wrong tool."""

    def shape(function: dict[str, Any]) -> dict[str, Any]:
        arguments = {**function["parameters"], "additionalProperties": False}
        return {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "enum": [function["name"]]},
                "arguments": arguments,
            },
            "required": ["tool", "arguments"],
            "additionalProperties": False,
        }

    shapes = [shape(tool["function"]) for tool in tools]
    return shapes[0] if len(shapes) == 1 else {"anyOf": shapes}


def _describe_tools(tools: tuple[dict[str, Any], ...]) -> str:
    """The schema is not shown to the model, so say what each tool and argument means."""
    lines = ['Reply with JSON: {"tool": name, "arguments": {...}}. Tools:']
    for tool in tools:
        function = tool["function"]
        lines.append(f"- {function['name']}: {function['description']}")
        for name, rule in function["parameters"]["properties"].items():
            if rule.get("description"):
                lines.append(f"    {name}: {rule['description']}")
    return "\n".join(lines)


def _tool_call[T: BaseModel](schema: type[T], message: Any) -> T:
    """Accept only a call to one of the offered tools, with JSON arguments."""
    calls = message.tool_calls
    if not calls:
        raise ModelUnavailable("The model did not use a tool.")
    name = calls[0].function.name
    offered = cast(type[ToolTurn], schema).tools
    if name not in {tool["function"]["name"] for tool in offered}:
        raise ModelUnavailable("The model called a tool that was not offered.")
    arguments = json.loads(calls[0].function.arguments or "{}")
    return schema.model_validate({"tool": name, "arguments": arguments})


def build_model(config: Settings) -> ChatModel | OllamaModel | None:
    """Create the configured model, or ``None`` when agents should stay rule-based."""
    provider = config.model_provider
    if provider == "none":
        return None
    if not config.model_name.strip():
        raise ValueError("Set AETHERFORGE_MODEL_NAME when a model provider is configured.")
    if provider == "ollama":
        # A cold start loads several gigabytes, so the first call is allowed to be slow.
        return OllamaModel(config.ollama_url, config.model_name, context=config.ollama_context)
    key = {
        "groq": config.groq_api_key,
        "openai": config.openai_api_key,
        "openrouter": config.openrouter_api_key,
    }[provider]
    if key is None or not key.get_secret_value().strip():
        raise ValueError(f"The {provider} provider needs its API key in the local environment.")
    # Groq's free plan allows few requests a minute; the client waits and retries on 429.
    retries = 4 if provider == "groq" else 1
    return ChatModel(
        OpenAI(
            api_key=key.get_secret_value(),
            base_url=_BASE_URLS[provider],
            timeout=45.0,
            max_retries=retries,
        ),
        provider=provider,
        model=config.model_name,
        is_local=False,
        may_receive_source=config.allow_source_egress,
    )


class RouterAnswer(BaseModel):
    """Response contract of ``training/serve_router.py``."""

    model_config = ConfigDict(extra="forbid")

    specialists: list[str] = Field(min_length=1, max_length=4)
    model_id: str = Field(min_length=1, max_length=200)


class AdapterRouter:
    """Asks the locally served LoRA adapter which risk specialists a signal needs."""

    def __init__(self, base_url: str, *, timeout: float = 15.0) -> None:
        if not is_loopback(base_url):
            raise ValueError("AETHERFORGE_ROUTER_URL must point to this machine.")
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def route(self, signal: str, statements: tuple[str, ...]) -> RoutingDecision:
        request = urllib.request.Request(
            f"{self._base_url}/route",
            data=json.dumps({"signal": signal, "statements": list(statements)}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            answer = RouterAnswer.model_validate_json(response.read(16_384))
        # RoutingDecision rejects unknown or repeated specialists.
        return RoutingDecision(
            tuple(answer.specialists),
            answer.model_id,
            "fine-tuned adapter classified the signal and approved statements",
        )

    def is_ready(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self._base_url}/health", timeout=1.5) as response:
                return response.status == 200
        except OSError:
            return False
