"""The hosted runner authenticates without changing the local runner path."""

import urllib.request
from io import BytesIO

import pytest
from aetherforge_api.pagination_agent import runner_headers
from aetherforge_api.settings import settings


def test_local_runner_does_not_request_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fixed_runner_auth", "none")
    assert runner_headers() == {"Content-Type": "application/json"}


def test_private_cloud_runner_uses_an_audience_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fixed_runner_auth", "google")
    monkeypatch.setattr(settings, "fixed_runner_url", "https://runner.example.run.app/")

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> BytesIO:
        assert request.full_url.endswith("audience=https%3A%2F%2Frunner.example.run.app")
        assert request.get_header("Metadata-flavor") == "Google"
        assert timeout == 5
        return BytesIO(b"signed-token")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert runner_headers() == {
        "Content-Type": "application/json",
        "Authorization": "Bearer signed-token",
    }


def test_cloud_runner_requires_https_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "fixed_runner_auth", "google")
    monkeypatch.setattr(settings, "fixed_runner_url", "http://runner.example")
    with pytest.raises(ValueError, match="HTTPS runner URL"):
        runner_headers()
