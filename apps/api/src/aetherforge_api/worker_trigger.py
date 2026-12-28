"""Optionally ask GitHub Actions to start the hosted worker after a run is queued."""

import json
import logging
import urllib.request

from aetherforge_api.settings import settings

logger = logging.getLogger(__name__)
WORKFLOW = "hosted-demo.yml"


def start_hosted_worker() -> None:
    """Dispatch the workflow if configured. The run stays queued when this fails."""
    token = settings.worker_dispatch_token
    repository = settings.worker_dispatch_repository
    if token is None or repository is None:
        return
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}/actions/workflows/{WORKFLOW}/dispatches",
        data=json.dumps({"ref": "main", "inputs": {"operation": "run-worker"}}).encode(),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token.get_secret_value()}",
            "Content-Type": "application/json",
            "User-Agent": "AetherForge",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5):
            pass
    except OSError as error:
        # The error type only: provider responses must never reach logs with the token.
        logger.warning("The hosted worker was not started (%s)", type(error).__name__)
