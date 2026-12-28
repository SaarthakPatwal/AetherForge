"""The hosted entrypoint gates the dashboard and API with one demo login."""

from aetherforge_api.basic_auth import BasicAuthGate
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient


def test_demo_gate_rejects_anonymous_and_invalid_credentials() -> None:
    api = FastAPI()

    @api.get("/data")
    def data(request: Request) -> dict[str, str]:
        return {"authorization": request.headers.get("Authorization", "")}

    with TestClient(BasicAuthGate(api, "owner", "secret")) as client:
        anonymous = client.get("/data")
        assert anonymous.status_code == 401
        assert anonymous.headers["www-authenticate"] == 'Basic realm="AetherForge"'
        assert client.get("/data", auth=("owner", "wrong")).status_code == 401
        assert client.get("/data", headers={"Authorization": "Basic !!!"}).status_code == 401
        assert client.get("/data", auth=("owner", "secret")).json() == {"authorization": ""}
