"""Vercel entrypoint for the private AetherForge demo."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "apps/api/src"), str(ROOT / "packages/aetherforge_core/src")]

from aetherforge_api.hosted import app  # noqa: E402

__all__ = ["app"]
