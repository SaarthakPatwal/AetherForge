"""Opt-in repair cases for the operator's own local Python projects.

A case names one file that may be changed and the tests that must go from
failing to passing. The project is only ever copied, never written to.
"""

import json
import re
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from aetherforge_core.repair.cases import RepairCase
from aetherforge_core.repair.patching import MAX_SOURCE_CHARS

MAX_PROJECT_FILES = 500
MAX_PROJECT_BYTES = 5 * 1024 * 1024
RUNNERS = ("unittest", "pytest")
_SKIPPED_FOLDERS = {"__pycache__", "node_modules", "venv", "env", "build", "dist", "secrets"}
_SECRET_NAMES = (
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "id_rsa*",
    "id_ed25519*",
    "*secret*.json",
    "*credential*",
)


def load_local_cases(catalog: Path) -> tuple[RepairCase, ...]:
    """Read the operator's case file; a missing file means no local cases."""
    if not catalog.is_file():
        return ()
    rows = cast(list[dict[str, Any]], json.loads(catalog.read_text(encoding="utf-8")))
    fields: list[dict[str, Any]] = [{**row, "keywords": tuple(row["keywords"])} for row in rows]
    cases = tuple(RepairCase(**row) for row in fields)
    if len({case.id for case in cases}) != len(cases):
        raise ValueError("Local case IDs must be unique.")
    for case in cases:
        validate_local_case(case)
    return cases


def save_local_cases(catalog: Path, cases: tuple[RepairCase, ...]) -> None:
    catalog.write_text(
        json.dumps([asdict(case) for case in cases], indent=2) + "\n", encoding="utf-8"
    )


def validate_local_case(case: RepairCase) -> None:
    """Keep the target and tests inside the project, readable, and not secret."""
    if not case.id.startswith("local-"):
        raise ValueError("A local case ID must start with 'local-'.")
    if case.project is None or not Path(case.project).is_dir():
        raise ValueError(f"The project folder of {case.id} does not exist.")
    if case.runner not in RUNNERS:
        raise ValueError("The test runner must be unittest or pytest.")
    if case.reference_diff is not None:
        raise ValueError("A local case has no recorded fix.")
    root = Path(case.project).resolve()
    for name in (case.target, case.checks):
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or path.suffix != ".py":
            raise ValueError(f"{name} must be a Python file inside the project.")
        if _excluded(path.relative_to(root)):
            raise ValueError(f"{name} is in a folder that is never copied.")
    if case.target == case.checks:
        raise ValueError("The tests cannot be the file being repaired.")
    if len((root / case.target).read_text(encoding="utf-8")) > MAX_SOURCE_CHARS:
        raise ValueError(f"{case.target} is larger than {MAX_SOURCE_CHARS} characters.")


def copy_project(project: Path, destination: Path) -> None:
    """Copy a bounded project without hidden folders, environments, links, or key files."""
    files = 0
    size = 0
    for folder, folders, names in project.walk():
        folders[:] = [
            name
            for name in folders
            if not _excluded(Path(name)) and not (folder / name).is_symlink()
        ]
        for name in names:
            source = folder / name
            if source.is_symlink() or name.startswith(".") or _secret(name):
                continue
            files += 1
            size += source.stat().st_size
            if files > MAX_PROJECT_FILES or size > MAX_PROJECT_BYTES:
                raise ValueError("The project is too large to copy into the sandbox.")
            target = destination / source.relative_to(project)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def case_id_for(project: Path, target: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", f"{project.name} {Path(target).stem}".lower())
    return f"local-{words.strip('-')}"[:64]


def _excluded(relative: Path) -> bool:
    folders = relative.parts if relative.suffix == "" else relative.parts[:-1]
    return any(part.startswith(".") or part in _SKIPPED_FOLDERS for part in folders)


def _secret(name: str) -> bool:
    return any(Path(name.lower()).match(pattern) for pattern in _SECRET_NAMES)
