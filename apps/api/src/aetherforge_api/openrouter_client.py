"""Bounded, schema-validated OpenRouter requests over its OpenAI-compatible API."""

from openai import OpenAI
from pydantic import BaseModel

from aetherforge_api.settings import Settings


def build_openrouter_client(config: Settings) -> OpenAI:
    if (
        config.openrouter_api_key is None
        or not config.openrouter_api_key.get_secret_value().strip()
    ):
        raise ValueError("OpenRouter requires OPENROUTER_API_KEY.")
    return OpenAI(
        api_key=config.openrouter_api_key.get_secret_value(),
        base_url="https://openrouter.ai/api/v1",
        timeout=30.0,
        max_retries=0,
    )


def request_structured[T: BaseModel](
    client: OpenAI,
    *,
    model: str,
    system: str,
    user: str,
    schema: type[T],
    max_tokens: int,
) -> T:
    """Require schema support and validate provider output before it enters the workflow."""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=max_tokens,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": True,
                "schema": schema.model_json_schema(),
            },
        },
        extra_body={"provider": {"require_parameters": True}},
    )
    if len(response.choices) != 1 or response.choices[0].finish_reason != "stop":
        raise ValueError("OpenRouter returned an incomplete response.")
    message = response.choices[0].message
    if message.refusal or not message.content:
        raise ValueError("OpenRouter returned no structured response.")
    return schema.model_validate_json(message.content)
