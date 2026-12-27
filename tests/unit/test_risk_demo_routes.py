"""Synthetic risk reports are accessible without the repair database."""

import json
from pathlib import Path

import pytest
from aetherforge_api.main import app
from aetherforge_core.risk_catalog import load_cases
from fastapi.testclient import TestClient


def test_risk_demo_api_recruits_distinct_teams_and_excludes_unapproved_evidence() -> None:
    with TestClient(app) as client:
        cases = client.get("/api/v1/risk-demo/cases")
        assert cases.status_code == 200
        assert {item["id"] for item in cases.json()} == {
            "synthetic-incident-001",
            "synthetic-policy-001",
        }

        incident = client.get("/api/v1/risk-demo/cases/synthetic-incident-001/report")
        policy = client.get("/api/v1/risk-demo/cases/synthetic-policy-001/report")
        assert incident.status_code == policy.status_code == 200
        first, second = incident.json(), policy.json()
        assert first["status"] == second["status"] == "awaiting_review"
        assert len(first["recruited_agents"]) == len(second["recruited_agents"]) == 4
        assert "Incident analyst" in first["recruited_agents"]
        assert "Policy analyst" in second["recruited_agents"]
        assert "inc-unapproved-1" not in json.dumps(first)
        assert first["contradictions"]
        assert second["contradictions"]
        assert first["dissolved"] is False

        missing = client.get("/api/v1/risk-demo/cases/unknown/report")
        assert missing.status_code == 404


def test_risk_catalog_rejects_duplicate_case_ids(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    case: dict[str, object] = {
        "id": "duplicate",
        "scenario": "incident",
        "signal": "Synthetic",
        "evidence": [],
    }
    path.write_text(json.dumps([case, case]), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        load_cases(path)


def test_risk_demo_page_and_assets_are_served_without_database() -> None:
    with TestClient(app) as client:
        page = client.get("/risk-demo/")
        assert page.status_code == 200
        assert "Content-Security-Policy" in page.text
        assert "synthetic" in page.text.casefold()
        assert client.get("/risk-demo/app.js").status_code == 200
        assert client.get("/risk-demo/style.css").status_code == 200
