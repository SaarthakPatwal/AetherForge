"""OpenRouter planning uses a bounded request and validates the returned plan."""

import json
from uuid import uuid4

import httpx2
import pytest
from aetherforge_api.model_planner import OpenRouterPlanner, build_planner
from aetherforge_api.settings import Settings
from openai import OpenAI
from pydantic import ValidationError


@pytest.mark.parametrize("mode", ["valid", "invalid", "truncated", "refusal"])
def test_openrouter_plan(mode: str) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/api/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "test/model"
        assert body["max_tokens"] == 2500
        assert body["provider"] == {"require_parameters": True}
        assert body["response_format"]["type"] == "json_schema"
        assert body["response_format"]["json_schema"]["strict"] is True
        assert "tools" not in body
        assert "repository source" not in str(body)
        content = json.dumps(
            {
                role: {"title": role, "description": "Check the objective"}
                for role in ("inspect", "repair", "review")
            }
        )
        if mode == "invalid":
            content = "{}"
        return httpx2.Response(
            200,
            json={
                "id": "chatcmpl_test",
                "object": "chat.completion",
                "created": 0,
                "model": "test/model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "length" if mode == "truncated" else "stop",
                        "message": {
                            "role": "assistant",
                            "content": None if mode == "refusal" else content,
                            "refusal": "Cannot help" if mode == "refusal" else None,
                        },
                    }
                ],
            },
        )

    with OpenAI(
        api_key="test-only",
        base_url="https://openrouter.ai/api/v1",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond)),
    ) as client:
        planner = OpenRouterPlanner(client, "test/model")
        if mode != "valid":
            with pytest.raises((ValueError, ValidationError)):
                planner.create_plan(objective_id=uuid4(), objective="Fix pagination")
            return
        plan = planner.create_plan(objective_id=uuid4(), objective="Fix pagination")
        assert len(plan.tasks) == 3
        assert [task.required_capabilities for task in plan.tasks] == [
            ("python.inspect",),
            ("python.repair",),
            ("python.review",),
        ]
        assert len(plan.dependencies) == 2


def test_openrouter_requires_key() -> None:
    config = Settings.model_validate(
        {
            "postgres_db": "test",
            "postgres_user": "test",
            "postgres_password": "test",
            "AETHERFORGE_PLANNER_PROVIDER": "openrouter",
            "AETHERFORGE_PLANNER_MODEL": "test/model",
            "openrouter_api_key": None,
        }
    )
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        build_planner(config)
