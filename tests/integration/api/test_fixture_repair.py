"""Opt-in Docker acceptance case using the public API and rollback-only PostgreSQL fixtures."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import pytest
from aetherforge_api.automated_review_store import save_automated_review
from aetherforge_api.automated_reviewer import ReviewAssessment
from aetherforge_api.repository_inspection import RepositoryFile, RepositorySnapshot
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.schemas.test_execution import TestExecutionResponse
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
        if objective == "Repair pagination for partial pages":
            path = "evaluation/pagination_repair/pages.py"
            source = (EVALUATION.parent / path).read_text()
            digest = hashlib.sha256(source.encode()).hexdigest()
            return RepositorySnapshot(
                "demo/pages", digest, ref, 1, (RepositoryFile(path, digest, digest, source),)
            )
        source = (CASE / "parser.py").read_text()
        digest = hashlib.sha256(source.encode()).hexdigest()
        return RepositorySnapshot(
            "demo/parser", digest, ref, 1, (RepositoryFile("parser.py", digest, digest, source),)
        )


@pytest.mark.skipif(os.getenv("AETHERFORGE_DOCKER_CASE") != "1", reason="opt-in fixture containers")
@pytest.mark.parametrize(
    "objective", ["Repair parser whitespace handling", "Repair pagination for partial pages"]
)
def test_stored_proposal_repairs_fixture(
    objective: str, api_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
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
            "objective": objective,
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
    if objective == "Repair pagination for partial pages":
        assert api_client.get(url).json()["status"] == "awaiting_review"
        (proposal,) = api_client.get(url + "/patch-proposals").json()
        assert "(items + size - 1) // size" in proposal["diff"]
        events = api_client.get(url + "/events").json()
        assert [item["event_type"] for item in events[-2:]] == [
            "task.completed",
            "repair.reviewed",
        ]
        reviews_response = api_client.get(url + "/automated-reviews")
        assert reviews_response.status_code == 200
        (review,) = reviews_response.json()
        assert review["proposal_id"] == proposal["id"]
        assert review["verdict"] == "pass"
        assert review["reviewer_model"] == "fixed-policy-v1"
        review_task = next(
            task
            for task in api_client.get(url + "/tasks").json()
            if "python.review" in task["required_capabilities"]
        )
        assert review_task["status"] == "completed"
        with pytest.raises(ValueError, match="must belong to the owned run"):
            save_automated_review(
                db_session,
                owner_id=owner,
                run_id=uuid4(),
                proposal_id=UUID(proposal["id"]),
                reviewer_model="fixed-policy-v1",
                assessment=ReviewAssessment(verdict="pass", summary="Valid checks."),
            )
        test_evidence = api_client.get(url + "/tests")
        assert test_evidence.status_code == 200
        evidence = [
            TestExecutionResponse.model_validate(item)
            for item in cast(list[dict[str, object]], test_evidence.json())
        ]
        assert [item.phase for item in evidence] == ["baseline", "patched"]
        assert [item.exit_code for item in evidence] == [1, 0]
        assert all(item.duration_ms >= 0 for item in evidence)
        assert all(item.image_digest.startswith("python@sha256:") for item in evidence)
        monkeypatch.setattr(settings, "demo_owner_subject", f"other-{uuid4()}")
        assert api_client.get(url + "/tests").status_code == 404
        assert api_client.get(url + "/automated-reviews").status_code == 404
        assert proposal["diff_hash"] in next(
            event["summary"] for event in events if event["event_type"] == "repair.verified"
        )
        return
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
