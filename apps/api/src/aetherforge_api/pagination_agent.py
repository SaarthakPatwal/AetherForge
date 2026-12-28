"""Worker integration for the bundled pagination repair evaluation."""

import hashlib
import json
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from aetherforge_api.models import PatchProposalRecord, TaskRecord, TestExecutionRecord
from aetherforge_api.patch_proposal_store import create_patch_proposal
from aetherforge_api.repository_inspection import RepositorySnapshot
from aetherforge_api.run_store import append_run_event
from aetherforge_api.schemas.patch_proposal import validate_unified_diff
from aetherforge_api.settings import settings

OBJECTIVE = "Repair pagination for partial pages"
TARGET = "evaluation/pagination_repair/pages.py"
ROOT = Path(__file__).resolve().parents[4]


class CheckResult(BaseModel):
    exit_code: int
    duration_ms: int
    output: str


class VerifiedRepair(BaseModel):
    fixture: str
    verified: bool
    diff: str
    diff_sha256: str
    image: str
    source_hash: str
    baseline: CheckResult
    patched: CheckResult


def runner_headers() -> dict[str, str]:
    """Authenticate to a private Cloud Run runner when explicitly configured."""
    headers = {"Content-Type": "application/json"}
    if settings.fixed_runner_auth != "google":
        return headers
    if not settings.fixed_runner_url or not settings.fixed_runner_url.startswith("https://"):
        raise ValueError("Google runner authentication requires an HTTPS runner URL.")
    audience = settings.fixed_runner_url.rstrip("/")
    metadata_url = (
        "http://metadata.google.internal/computeMetadata/v1/instance/"
        "service-accounts/default/identity?" + urlencode({"audience": audience})
    )
    token_request = urllib.request.Request(metadata_url, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(token_request, timeout=5) as response:
        token = response.read(16_384).decode("utf-8").strip()
    if not token:
        raise ValueError("Google runner identity token was empty.")
    headers["Authorization"] = f"Bearer {token}"
    return headers


def verify_case(snapshot: RepositorySnapshot) -> VerifiedRepair:
    source = (ROOT / TARGET).read_text()
    if not any(
        item.path == TARGET and item.content.replace("\r\n", "\n") == source
        for item in snapshot.files
    ):
        raise ValueError("The inspected source does not match the pagination fixture.")
    if settings.fixed_runner_url:
        request = urllib.request.Request(
            settings.fixed_runner_url.rstrip("/") + "/verify/pagination",
            data=json.dumps({"source_hash": hashlib.sha256(source.encode()).hexdigest()}).encode(),
            headers=runner_headers(),
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=100) as response:
            repair = VerifiedRepair.model_validate_json(response.read(32_768))
    else:
        result = subprocess.run(
            [sys.executable, str(ROOT / "evaluation/verify_pagination_repair.py")],
            capture_output=True,
            timeout=100,
            check=True,
        )
        repair = VerifiedRepair.model_validate_json(result.stdout)
    if (
        repair.fixture != "pagination_repair"
        or not repair.verified
        or repair.source_hash != hashlib.sha256(source.encode()).hexdigest()
        or repair.diff_sha256 != hashlib.sha256(repair.diff.encode()).hexdigest()
        or repair.baseline.exit_code != 1
        or repair.patched.exit_code != 0
    ):
        raise ValueError("Fixed repair evidence did not validate.")
    return repair


def save_verified(
    session: Session, owner_id: UUID, run_id: UUID, revision: str, repair: VerifiedRepair
) -> PatchProposalRecord:
    task = session.scalars(
        select(TaskRecord).where(
            TaskRecord.run_id == run_id,
            TaskRecord.required_capabilities.contains(["python.repair"]),
        )
    ).one()
    record = create_patch_proposal(
        session,
        owner_id=owner_id,
        run_id=run_id,
        task_id=task.id,
        base_revision=revision,
        diff=validate_unified_diff(repair.diff),
        summary="Count a partial final page using integer ceiling division.",
    )
    if record is None:
        raise ValueError("Run unavailable.")
    session.add_all(
        TestExecutionRecord(
            run_id=run_id,
            phase=phase,
            command_profile="python-unittest-v1",
            exit_code=result.exit_code,
            duration_ms=result.duration_ms,
            output=result.output[-8192:],
            image_digest=repair.image,
        )
        for phase, result in (("baseline", repair.baseline), ("patched", repair.patched))
    )
    session.flush()
    append_run_event(
        session,
        owner_id=owner_id,
        run_id=run_id,
        event_type="repair.verified",
        summary=f"Pagination fixture: baseline exit {repair.baseline.exit_code}, patched exit "
        f"{repair.patched.exit_code}. Diff SHA-256 {record.diff_hash}.",
    )
    return record
