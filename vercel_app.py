"""Vercel entrypoint for the private, single-owner AetherForge demo."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "apps/api/src"), str(ROOT / "packages/aetherforge_core/src")]

from aetherforge_api.basic_auth import BasicAuthGate  # noqa: E402
from aetherforge_api.main import app as api  # noqa: E402

app = BasicAuthGate(api, os.environ["APP_USER"], os.environ["APP_PASSWORD"])
