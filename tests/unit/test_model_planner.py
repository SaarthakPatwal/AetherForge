"""Exercise the real SDK with a local HTTP transport, without paid API calls."""

import json
from uuid import uuid4

import httpx2
import pytest
from aetherforge_api.model_planner import OpenAIPlanner, StructuredPlan, build_planner
from aetherforge_api.settings import Settings
from openai import APIError, OpenAI
from pydantic import ValidationError


@pytest.mark.parametrize(
    "mode", ["valid", "refusal", "incomplete", "invalid", "api_error", "timeout"]
)
def test_provider_plan(mode: str) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert body["store"] is False
        assert body["max_output_tokens"] == 2500
        assert body["text"]["format"]["strict"] is True
        assert "tools" not in body
        if mode == "timeout":
            raise httpx2.ReadTimeout("Simulated provider timeout", request=request)
        if mode == "api_error":
            return httpx2.Response(429, json={"error": {"message": "Rate limited"}})
        content: dict[str, object] = {
            "type": "output_text",
            "annotations": [],
            "text": json.dumps(
                {
                    role: {"title": role, "description": "Check partial pages"}
                    for role in ("inspect", "repair", "review")
                }
            ),
        }
        if mode == "refusal":
            content = {"type": "refusal", "refusal": "Cannot plan this objective"}
        elif mode == "invalid":
            content["text"] = "{}"
        return httpx2.Response(
            200,
            json={
                "id": "resp_test",
                "object": "response",
                "created_at": 0,
                "model": "test-model",
                "status": "incomplete" if mode == "incomplete" else "completed",
                "incomplete_details": {"reason": "max_output_tokens"}
                if mode == "incomplete"
                else None,
                "output": [
                    {
                        "type": "message",
                        "id": "msg_test",
                        "role": "assistant",
                        "status": "completed",
                        "content": [content],
                    }
                ],
            },
        )

    with OpenAI(
        api_key="test-only",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond)),
    ) as client:
        planner = OpenAIPlanner(client, "test-model")
        objective_id = uuid4()
        if mode != "valid":
            with pytest.raises((ValueError, APIError)):
                planner.create_plan(objective_id=objective_id, objective="Fix pagination")
            return
        plan = planner.create_plan(objective_id=objective_id, objective="Fix pagination")
        assert len(plan.tasks) == 3
        assert [task.required_capabilities for task in plan.tasks] == [
            ("python.inspect",),
            ("python.repair",),
            ("python.review",),
        ]
        assert all(task.objective_id == objective_id for task in plan.tasks)
        assert plan.dependencies[0].depends_on_task_id == plan.tasks[0].id


def test_reject_blank_model_text() -> None:
    with pytest.raises(ValidationError):
        StructuredPlan.model_validate(
            {role: {"title": " ", "description": "x"} for role in ("inspect", "repair", "review")}
        )


def test_provider_requires_explicit_configuration() -> None:
    config = Settings.model_validate(
        {
            "postgres_db": "test",
            "postgres_user": "test",
            "postgres_password": "test",
            "AETHERFORGE_PLANNER_PROVIDER": "openai",
            "AETHERFORGE_PLANNER_MODEL": "",
            "openai_api_key": None,
        }
    )
    with pytest.raises(ValueError, match="requires"):
        build_planner(config)
