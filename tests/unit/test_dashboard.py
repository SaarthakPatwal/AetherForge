"""The local workspace is served without requiring database access."""

from aetherforge_api.main import app
from fastapi.testclient import TestClient


def test_dashboard_assets_and_browser_policy() -> None:
    with TestClient(app) as client:
        page = client.get("/dashboard/")
        assert page.status_code == 200
        assert "Content-Security-Policy" in page.text
        assert "default-src 'self'" in page.text
        assert client.get("/dashboard/app.js").status_code == 200
        assert client.get("/dashboard/style.css").status_code == 200
        assert client.get("/dashboard/missing.js").status_code == 404
