"""The public showcase exposes only read-only fictional investigations."""

from aetherforge_api.public_demo import app
from fastapi.testclient import TestClient


def test_public_demo_serves_cases_and_browser_without_database() -> None:
    with TestClient(app) as client:
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/risk-demo/"
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/risk-demo/").status_code == 200
        assert client.get("/risk-demo/app.js").status_code == 200
        assert len(client.get("/api/v1/risk-demo/cases").json()) == 3
        assert (
            client.get("/api/v1/risk-demo/cases/synthetic-incident-001/report").json()["report"][
                "status"
            ]
            == "awaiting_review"
        )


def test_public_demo_excludes_repair_and_schema_routes() -> None:
    with TestClient(app) as client:
        for path in ("/dashboard/", "/api/v1/runs", "/api/v1/repositories", "/docs"):
            assert client.get(path).status_code == 404
        assert client.post("/api/v1/risk-demo/cases").status_code == 405
