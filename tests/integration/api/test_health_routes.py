"""Integration tests for API health probes."""

from typing import Any, Protocol

from aetherforge_api.schemas.health import HealthResponse


class HealthResponseClient(Protocol):
    """Test-client response interface for health route assertions."""

    status_code: int

    def json(self) -> Any: ...


class HealthTestClient(Protocol):
    """GET request interface for the health route tests."""

    def get(self, url: str) -> HealthResponseClient: ...


def test_liveness_reports_api_process_is_responding(api_client: HealthTestClient) -> None:
    response = api_client.get("/health")

    assert response.status_code == 200
    assert response.json() == HealthResponse(status="ok").model_dump()


def test_readiness_checks_database_connection(api_client: HealthTestClient) -> None:
    response = api_client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == HealthResponse(status="ready").model_dump()
