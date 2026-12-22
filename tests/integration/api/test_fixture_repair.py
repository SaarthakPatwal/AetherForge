"""Opt-in Docker acceptance case using the public API and rollback-only PostgreSQL fixtures."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from aetherforge_api.repository_inspection import RepositoryFile, RepositorySnapshot
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.seed_agents import seed_demo_agents
from aetherforge_api.settings import AllowedGitHubRepository, settings
from aetherforge_api.worker import RunWorker
from aetherforge_core.domain.fake_planner_model import DeterministicFakePlannerModel
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

EVALUATION = Path(__file__).resolve().parents[3] / "evaluation"
CASE = EVALUATION / "parser_repair"


class FixtureReader:
    def inspect(self, *, provider_repo_id: str, ref: str, objective: str) -> RepositorySnapshot:
        source = (CASE / "parser.py").read_text()
        digest = hashlib.sha256(source.encode()).hexdigest()
        return RepositorySnapshot(
            "demo/parser", digest, ref, 1, (RepositoryFile("parser.py", digest, digest, source),)
        )


@pytest.mark.skipif(os.getenv("AETHERFORGE_DOCKER_CASE") != "1", reason="opt-in fixture containers")
def test_stored_proposal_repairs_fixture(
    api_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    subject = f"fixture-{uuid4()}"
    monkeypatch.setattr(settings, "demo_owner_subject", subject)
    seed_demo_repositories(
        db_session,
        owner_subject=subject,
        repositories=[
            AllowedGitHubRepository(
                provider_repo_id=str(uuid4().int % 10**10), display_name="Parser"
            )
        ],
    )
    seed_demo_agents(db_session)
    from aetherforge_api.run_store import get_active_owner_id

    owner = get_active_owner_id(db_session, subject)
    assert owner is not None
    repo = api_client.get("/api/v1/repositories").json()[0]
    created = api_client.post(
        "/api/v1/runs",
        json={
            "repository_id": repo["id"],
            "objective": "Repair parser whitespace handling",
            "limits": {"max_duration_seconds": 90, "max_retries": 0, "max_tool_calls": 5},
        },
    )
    assert created.status_code == 201
    url = "/api/v1/runs/" + created.json()["id"]
    sessions = sessionmaker(
        bind=db_session.connection(),
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    assert RunWorker(
        sessions, DeterministicFakePlannerModel(), owner_id=owner, repository_reader=FixtureReader()
    ).run_once()
    repair = next(
        t
        for t in api_client.get(url + "/tasks").json()
        if "python.repair" in t["required_capabilities"]
    )
    proposal = api_client.post(
        url + "/patch-proposals",
        json={
            "task_id": repair["id"],
            "base_revision": api_client.get(url).json()["base_revision"],
            "summary": "Trim whitespace before handling empty counts.",
            "diff": (CASE / "proposal.diff").read_text(),
        },
    )
    assert proposal.status_code == 201
    stored = api_client.get(url + "/patch-proposals").json()[0]
    result = subprocess.run(
        [sys.executable, str(EVALUATION / "verify_parser_repair.py"), "--proposal-stdin"],
        input=stored["diff"].encode(),
        capture_output=True,
        timeout=100,
        check=True,
    )
    report = json.loads(result.stdout)
    assert report["verified"] is True
    assert report["diff_sha256"] == stored["diff_hash"]
