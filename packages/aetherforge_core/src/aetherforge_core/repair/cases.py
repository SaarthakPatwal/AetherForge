"""Administrator-approved repair cases: the allowlist for executing patched code."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class RepairCase:
    """One target file with held-out checks that agents never see."""

    id: str
    title: str
    objective: str
    target: str
    checks: str
    expected_tests: int
    keywords: tuple[str, ...]
    reference_diff: str | None = None
    # Set only for the operator's own projects; bundled cases live in this repository.
    project: str | None = None
    runner: str = "unittest"
    image: str | None = None

    @property
    def check_module(self) -> str:
        return Path(self.checks).stem

    def root(self, bundled_root: Path) -> Path:
        """The folder that ``target`` and ``checks`` are relative to."""
        return Path(self.project) if self.project else bundled_root


def load_repair_cases(
    root: Path, catalog: str = "evaluation/repair_cases.json"
) -> tuple[RepairCase, ...]:
    """Load the catalog and refuse paths outside the evaluation folder."""
    rows = json.loads((root / catalog).read_text(encoding="utf-8"))
    cases = tuple(
        RepairCase(**{**row, "keywords": tuple(row["keywords"])})  # type: ignore[arg-type]
        for row in rows
    )
    if len({case.id for case in cases}) != len(cases):
        raise ValueError("Repair case IDs must be unique.")
    base = (root / "evaluation").resolve()
    for case in cases:
        for name in filter(None, (case.target, case.checks, case.reference_diff)):
            if not (root / name).resolve().is_relative_to(base):
                raise ValueError("Repair case files must stay inside the evaluation folder.")
    return cases


def read_source(root: Path, relative: str) -> str:
    """Read a bundled file with stable line endings on every platform."""
    return (root / relative).read_bytes().decode("utf-8").replace("\r\n", "\n")


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def match_case(objective: str, cases: tuple[RepairCase, ...]) -> RepairCase | None:
    """Match an objective by keywords; an ambiguous or empty match selects nothing."""
    normalized = objective.strip().casefold()
    exact = next((case for case in cases if case.objective.casefold() == normalized), None)
    if exact is not None:
        return exact
    words = set(re.findall(r"[a-z]+", normalized))
    ranked = sorted((len(words & set(case.keywords)), case.id, case) for case in cases)
    if not ranked or ranked[-1][0] == 0:
        return None
    if len(ranked) > 1 and ranked[-1][0] == ranked[-2][0]:
        return None
    return ranked[-1][2]
