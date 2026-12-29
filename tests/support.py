"""Scripted stand-ins shared by tests; no network, GPU, or Docker."""

import io
import json
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aetherforge_api.repo_source import Fetch
from aetherforge_core.repair.cases import RepairCase, read_source, source_hash
from aetherforge_core.repair.sandbox import IMAGE, CheckResult, Verification
from aetherforge_core.swarm.contracts import ModelReply, ModelUnavailable
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
type Answer = dict[str, Any] | Exception


class ScriptedModel:
    """Returns queued answers by schema name; the last answer for a schema repeats."""

    model_id = "test/scripted"
    is_local = True

    def __init__(
        self, answers: dict[str, list[Answer]], *, may_receive_source: bool = True
    ) -> None:
        self._answers = answers
        self.may_receive_source = may_receive_source
        self.prompts: list[str] = []
        self.variations: list[int] = []

    def complete[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], max_tokens: int, variation: int = 0
    ) -> ModelReply[T]:
        self.prompts.append(user)
        self.variations.append(variation)
        queue = self._answers.get(schema.__name__)
        if not queue:
            raise ModelUnavailable("No scripted answer.")
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return ModelReply(schema.model_validate(answer), self.model_id, 10, 5)


def scripted_verifier(passes: Callable[[str], bool]) -> Callable[[RepairCase, str], Verification]:
    """Verify by a rule about the diff instead of by running a container."""

    def verify(case: RepairCase, diff: str) -> Verification:
        good = passes(diff)
        return Verification(
            case_id=case.id,
            source_hash=source_hash(read_source(ROOT, case.target)),
            diff_hash=source_hash(diff),
            image=IMAGE,
            baseline=CheckResult(1, 5, "FAILED (failures=1)"),
            patched=CheckResult(0 if good else 1, 5, "OK" if good else "AssertionError: 50 != 30"),
            verified=good,
        )

    return verify


BACKOFF = (
    "def retry_delay(attempt: int, base: float, cap: float) -> float:\n"
    '    """Return the wait before a retry. Attempts count from 1 and delays double."""\n'
    "    if attempt < 1:\n"
    '        raise ValueError("attempt must be at least 1")\n'
    "    return {}\n"
)
WRONG_FIX = BACKOFF.format("base * 2 ** (attempt - 1)")
RIGHT_FIX = BACKOFF.format("min(cap, base * 2 ** (attempt - 1))")


def repair_answers(*sources: str) -> dict[str, list[Answer]]:
    """Script a diagnosis, one proposal per source, and an advisory review."""
    return {
        "Diagnosis": [
            {
                "root_cause": "The exponent is one too large and the cap is ignored.",
                "failing_example": "retry_delay(1, 0.5, 60)",
                "fix_strategy": "Use attempt minus one and apply the cap.",
                "faulty_lines": [5],
                "confidence": "high",
            }
        ],
        "ProposedFile": [
            {"explanation": "Correct the exponent and cap.", "new_source": source}
            for source in sources
        ],
        "ReviewAnswer": [
            {
                "verdict": "pass",
                "summary": "The change is small and matches the objective.",
                "residual_risk": "Very large attempts may overflow.",
            }
        ],
    }


def zipped(files: dict[str, str]) -> bytes:
    """A GitHub-style archive: every file sits under one top folder."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for path, text in files.items():
            bundle.writestr(f"repo-main/{path}", text)
    return buffer.getvalue()


def repository_fetch(files: dict[str, str], asked: list[str] | None = None) -> Fetch:
    """Stand in for GitHub with one repository and one commit."""

    def fetch(url: str, accept: str, limit: int) -> bytes:
        if asked is not None:
            asked.append(url)
        if url.endswith("/commits/HEAD"):
            return ("a" * 40).encode()
        if "codeload" in url:
            return zipped(files)
        commit = {"message": "Change the cart total", "author": {"date": "2026-01-01T00:00:00Z"}}
        return json.dumps([{"sha": "b" * 40, "commit": commit}]).encode()

    return fetch
