"""Optionally start a hosted worker after a run is queued."""

import json
import logging
import os
import time
import urllib.request
from typing import Any

from aetherforge_api.settings import settings

logger = logging.getLogger(__name__)
_AZURE = "https://management.azure.com"
_JOBS_API = "2025-01-01"
_SECONDS_BETWEEN_RESTARTS = 180.0
_last_restart: float | None = None


def start_hosted_worker() -> None:
    """Start the worker job if one is configured. The run stays queued when this fails."""
    if settings.worker_job_id is None:
        return
    try:
        _start_azure_job(settings.worker_job_id)
    except (OSError, ValueError, KeyError) as error:
        # The error type only: provider responses must never reach logs with the token.
        logger.warning("The hosted worker was not started (%s)", type(error).__name__)


def restart_hosted_worker() -> None:
    """Start another worker for a run that was left behind, but not at every look at it."""
    global _last_restart
    now = time.monotonic()
    if _last_restart is not None and now - _last_restart < _SECONDS_BETWEEN_RESTARTS:
        return
    _last_restart = now
    start_hosted_worker()


def _start_azure_job(job_id: str) -> None:
    """Ask Azure to start the job, as the identity Azure gave this app."""
    question = urllib.request.Request(
        f"{os.environ['IDENTITY_ENDPOINT']}?resource={_AZURE}/&api-version=2019-08-01",
        headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]},
    )
    with urllib.request.urlopen(question, timeout=5) as response:
        answer: dict[str, Any] = json.loads(response.read(100_000))
    start = urllib.request.Request(
        f"{_AZURE}{job_id}/start?api-version={_JOBS_API}",
        data=b"",
        headers={"Authorization": f"Bearer {answer['access_token']}"},
        method="POST",
    )
    with urllib.request.urlopen(start, timeout=10):
        pass
