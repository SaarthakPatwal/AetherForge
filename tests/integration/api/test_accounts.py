"""Accounts keep each person's runs private and keep strangers out."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from urllib.request import Request
from uuid import UUID, uuid4

import pytest
from aetherforge_api import worker_trigger
from aetherforge_api.accounts import SESSION_COOKIE, issue_session, read_session
from aetherforge_api.models import RunRecord
from aetherforge_api.settings import Settings, settings
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy.orm import Session

PASSWORD = "correct horse battery"
LIMITS = {"max_duration_seconds": 300, "max_retries": 3, "max_tool_calls": 30}


@pytest.fixture
def client(api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(settings, "auth_mode", "accounts")
    monkeypatch.setattr(settings, "session_secret", SecretStr("s" * 40))
    monkeypatch.setattr(settings, "signup_code", SecretStr("let-me-in"))
    return api_client


def sign_up(client: TestClient, name: str, code: str = "let-me-in") -> Any:
    body = {"username": name, "password": PASSWORD, "invite_code": code}
    return client.post("/api/v1/auth/signup", json=body)


def new_name() -> str:
    return f"user-{uuid4().hex[:12]}"


def start_run(client: TestClient) -> Any:
    (repository,) = client.get("/api/v1/repositories").json()
    body = {"repository_id": repository["id"], "objective": "Fix pagination", "limits": LIMITS}
    return client.post("/api/v1/runs", json=body)


@pytest.mark.parametrize("path", ["runs", "agents", "repositories", "repair-cases", "runtime"])
def test_data_needs_a_signed_in_person(client: TestClient, path: str) -> None:
    assert client.get(f"/api/v1/{path}").status_code == 401
    client.cookies.set(SESSION_COOKIE, "bG9jYWwtZGVtbw==.9999999999.forged")
    assert client.get(f"/api/v1/{path}").status_code == 401


def test_each_person_sees_only_their_own_runs(client: TestClient) -> None:
    first, second = new_name(), new_name()
    assert sign_up(client, first).status_code == 201
    run = start_run(client)
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]

    client.cookies.clear()
    assert sign_up(client, second).status_code == 201
    assert client.get("/api/v1/runs").json() == []
    for path in ("", "/events", "/findings", "/calls", "/review", "/stream"):
        assert client.get(f"/api/v1/runs/{run_id}{path}").status_code == 404, path
    assert client.post(f"/api/v1/runs/{run_id}/cancel").status_code == 404

    client.cookies.clear()
    login = {"username": first.upper(), "password": PASSWORD}
    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    assert [item["id"] for item in client.get("/api/v1/runs").json()] == [run_id]
    assert client.post("/api/v1/auth/logout").status_code == 200
    client.cookies.clear()
    assert client.get("/api/v1/runs").status_code == 401


def test_sign_up_needs_the_invite_code_and_a_free_name(client: TestClient) -> None:
    name = new_name()
    assert sign_up(client, name, code="guess").status_code == 403
    assert sign_up(client, name).status_code == 201
    assert sign_up(client, name).status_code == 409


def test_repeated_wrong_passwords_lock_the_account(client: TestClient) -> None:
    name = new_name()
    sign_up(client, name)
    wrong = {"username": name, "password": "not the password"}
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json=wrong).status_code == 401
    right = {"username": name, "password": PASSWORD}
    assert client.post("/api/v1/auth/login", json=right).status_code == 429


def test_an_account_has_a_daily_run_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "daily_run_limit", 1)
    sign_up(client, new_name())
    assert start_run(client).status_code == 201
    assert start_run(client).status_code == 429


def test_sessions_expire_and_cannot_be_edited(client: TestClient) -> None:
    token = issue_session("local:someone", now=0)
    assert read_session(token, now=10) == "local:someone"
    assert read_session(token, now=8 * 24 * 3600) is None
    assert read_session(token.replace(".", ".9", 1), now=10) is None


def test_accounts_refuse_to_start_without_a_long_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(AETHERFORGE_AUTH_MODE="accounts", AETHERFORGE_SESSION_SECRET="short")  # pyright: ignore[reportCallIssue]


def test_the_single_owner_mode_has_no_sign_in(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/auth/me").json() == {"mode": "single", "username": None}
    assert api_client.post("/api/v1/auth/logout").status_code == 404


JOB = "/subscriptions/0-a/resourceGroups/demo/providers/Microsoft.App/jobs/aetherforge-worker"


def test_a_submitted_run_starts_the_azure_job_with_the_apps_own_identity(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[Request] = []

    def answer(request: Request, timeout: float) -> BytesIO:
        sent.append(request)
        return BytesIO(b'{"access_token": "short-lived"}')

    monkeypatch.setattr(worker_trigger.urllib.request, "urlopen", answer)
    monkeypatch.setattr(settings, "worker_job_id", JOB)
    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.test/token")
    monkeypatch.setenv("IDENTITY_HEADER", "platform-secret")
    sign_up(client, new_name())

    assert start_run(client).status_code == 201
    identity, start = sent
    assert identity.full_url.startswith("http://identity.test/token?resource=")
    assert identity.get_header("X-identity-header") == "platform-secret"
    assert start.full_url.startswith(f"https://management.azure.com{JOB}/start?")
    assert start.get_method() == "POST"
    assert start.get_header("Authorization") == "Bearer short-lived"


@pytest.mark.parametrize("has_identity", [False, True])
def test_a_run_is_kept_when_azure_cannot_start_the_job(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, has_identity: bool
) -> None:
    def fail(request: Request, timeout: float) -> None:
        raise OSError("network down")

    monkeypatch.setattr(worker_trigger.urllib.request, "urlopen", fail)
    monkeypatch.setattr(settings, "worker_job_id", JOB)
    monkeypatch.delenv("IDENTITY_ENDPOINT", raising=False)
    if has_identity:
        monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.test/token")
        monkeypatch.setenv("IDENTITY_HEADER", "platform-secret")
    sign_up(client, new_name())
    assert start_run(client).status_code == 201


def test_opening_a_run_that_was_left_behind_starts_another_worker(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[str] = []
    monkeypatch.setattr(settings, "worker_job_id", JOB)
    monkeypatch.setattr(worker_trigger, "_start_azure_job", started.append)
    monkeypatch.setattr(worker_trigger, "_last_restart", None)
    sign_up(client, new_name())
    run_id = start_run(client).json()["id"]
    page = f"/api/v1/runs/{run_id}"
    assert client.get(page).status_code == 200 and started == [JOB]

    # Azure never started the job.
    run = db_session.get_one(RunRecord, UUID(run_id))
    run.created_at = datetime.now(UTC) - timedelta(minutes=5)
    db_session.flush()
    client.get(page)
    # An open page asks every few seconds; one attempt is enough for now.
    client.get(page)
    assert started == [JOB, JOB]

    # Azure stopped the job in the middle of the run.
    monkeypatch.setattr(worker_trigger, "_last_restart", None)
    run.status, run.worker_seen_at = "executing", datetime.now(UTC)
    db_session.flush()
    client.get(page)
    assert len(started) == 2
    run.worker_seen_at = datetime.now(UTC) - timedelta(minutes=5)
    db_session.flush()
    client.get(page)
    assert len(started) == 3


def test_a_job_id_cannot_point_somewhere_else() -> None:
    with pytest.raises(ValidationError):
        Settings(AETHERFORGE_WORKER_JOB_ID="@evil.test/")  # pyright: ignore[reportCallIssue]


def test_repair_can_be_turned_off(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "repair_enabled", False)
    sign_up(client, new_name())
    assert client.get("/api/v1/runtime").json()["repair_enabled"] is False
    body = {"repository_id": str(uuid4()), "objective": "Fix pagination", "limits": LIMITS}
    refused = client.post("/api/v1/runs", json=body)
    assert refused.status_code == 503, refused.text
    assert "not available" in refused.json()["message"]
