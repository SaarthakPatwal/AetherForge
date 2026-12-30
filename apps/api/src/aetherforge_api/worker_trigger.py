"""Optionally start a hosted worker after a run is queued."""

import json
import logging
import os
import urllib.request
from typing import Any

from aetherforge_api.settings import settings

logger = logging.getLogger(__name__)
WORKFLOW = "hosted-demo.yml"
_AZURE = "https://management.azure.com"
_JOBS_API = "2025-01-01"


def start_hosted_worker() -> None:
    """Start whichever worker is configured. The run stays queued when this fails."""
    try:
        if settings.worker_job_id is not None:
            _start_azure_job(settings.worker_job_id)
        elif settings.worker_dispatch_token and settings.worker_dispatch_repository:
            _dispatch_workflow(
                settings.worker_dispatch_repository,
                settings.worker_dispatch_token.get_secret_value(),
            )
    except (OSError, ValueError, KeyError) as error:
        # The error type only: provider responses must never reach logs with the token.
        logger.warning("The hosted worker was not started (%s)", type(error).__name__)


def _start_azure_job(job_id: str) -> None:
    """Ask Azure to start the job, as the identity Azure gave this app."""
    question = urllib.request.Request(
        f"{os.environ['IDENTITY_ENDPOINT']}?resource={_AZURE}/&api-version=2019-08-01",
        headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]},
    )
    with urllib.request.urlopen(question, timeout=5) as response:
        answer: dict[str, Any] = json.loads(response.read(100_000))
    _post(f"{_AZURE}{job_id}/start?api-version={_JOBS_API}", str(answer["access_token"]), None)


def _dispatch_workflow(repository: str, token: str) -> None:
    _post(
        f"https://api.github.com/repos/{repository}/actions/workflows/{WORKFLOW}/dispatches",
        token,
        {"ref": "main", "inputs": {"operation": "run-worker"}},
        Accept="application/vnd.github+json",
    )


def _post(url: str, token: str, body: dict[str, Any] | None, **headers: str) -> None:
    request = urllib.request.Request(
        url,
        data=b"" if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "AetherForge",
            **headers,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10):
        pass
