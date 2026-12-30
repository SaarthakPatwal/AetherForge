"""Entry point for every public host. It never serves the workspace without a sign-in."""

import os

from aetherforge_api.basic_auth import BasicAuthGate
from aetherforge_api.main import app as api
from aetherforge_api.settings import settings

# Accounts mode has its own sign-in; otherwise one shared login guards everything, and a
# missing login stops the start.
app = (
    api
    if settings.auth_mode == "accounts"
    else BasicAuthGate(api, os.environ["APP_USER"], os.environ["APP_PASSWORD"])
)
