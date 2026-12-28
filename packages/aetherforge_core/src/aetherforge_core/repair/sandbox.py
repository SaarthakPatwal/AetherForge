"""Run a case's held-out checks before and after a patch, in a locked-down container."""

import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from aetherforge_core.repair.cases import RepairCase, read_source, source_hash
from aetherforge_core.repair.local import copy_project

IMAGE = "python@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76"
COMMAND_PROFILE = "python-unittest-v1"
_TIMEOUT_SECONDS = 30
_OUTPUT_LIMIT = 4096
TIMEOUT_EXIT_CODE = 124


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of one container run."""

    exit_code: int
    duration_ms: int
    output: str


@dataclass(frozen=True, slots=True)
class Verification:
    """Baseline and patched results for one exact diff."""

    case_id: str
    source_hash: str
    diff_hash: str
    image: str
    baseline: CheckResult
    patched: CheckResult
    verified: bool


class SandboxError(RuntimeError):
    """The sandbox itself could not run; this says nothing about the patch."""


def verify_patch(root: Path, case: RepairCase, diff: str) -> Verification:
    """Prove that the checks fail without the diff and pass with it."""
    if case.project is not None:
        return _verify_project(case, diff)
    source = read_source(root, case.target)
    with tempfile.TemporaryDirectory(prefix="aetherforge-case-") as temporary:
        workspace = Path(temporary)
        target = workspace / case.target
        target.parent.mkdir(parents=True)
        target.write_bytes(source.encode("utf-8"))
        checks = target.parent / Path(case.checks).name
        checks.write_bytes(read_source(root, case.checks).encode("utf-8"))
        baseline = run_checks(target.parent, case.check_module)
        if baseline.exit_code != 1 or "FAILED (" not in baseline.output:
            raise SandboxError("The baseline checks did not fail as expected.")
        _apply(workspace, case.target, diff, source)
        patched = run_checks(target.parent, case.check_module)
    return Verification(
        case_id=case.id,
        source_hash=source_hash(source),
        diff_hash=source_hash(diff),
        image=IMAGE,
        baseline=baseline,
        patched=patched,
        # Exit code alone is not trusted: patched code shares the test process.
        verified=patched.exit_code == 0
        and f"Ran {case.expected_tests} tests" in patched.output
        and patched.output.rstrip().endswith("OK"),
    )


def _apply(workspace: Path, target: str, diff: str, source: str) -> None:
    path = workspace / target
    before = path.read_bytes()
    applied = subprocess.run(
        ["git", "apply", f"--include={target}", "-"],
        cwd=workspace,
        input=diff.encode("utf-8"),
        capture_output=True,
        timeout=15,
        check=False,
    )
    if applied.returncode != 0 or path.read_bytes() == before or not source:
        raise ValueError("The diff does not apply to the approved target file.")


def check_baseline(case: RepairCase) -> CheckResult:
    """Run a local project's tests unchanged; raise unless they fail as a test run."""
    with _project_copy(case) as workspace:
        baseline = _run_tests(case, workspace)
    _failing_total(case.runner, baseline)
    return baseline


@contextmanager
def _project_copy(case: RepairCase) -> Generator[Path]:
    project = case.root(Path())
    with tempfile.TemporaryDirectory(prefix="aetherforge-project-") as temporary:
        workspace = Path(temporary) / "project"
        workspace.mkdir(mode=0o755)
        copy_project(project, workspace)
        # The diff is built from text with Unix line endings.
        (workspace / case.target).write_bytes(read_source(project, case.target).encode("utf-8"))
        yield workspace


def _run_tests(case: RepairCase, workspace: Path) -> CheckResult:
    if case.runner == "pytest":
        tests = ["pytest", "-q", "-p", "no:cacheprovider", Path(case.checks).as_posix()]
    else:
        tests = ["unittest", "-v", ".".join(Path(case.checks).with_suffix("").parts)]
    return _run_container(workspace, tests, case.image or IMAGE)


def _verify_project(case: RepairCase, diff: str) -> Verification:
    """Run a local project's tests on a filtered copy, before and after the patch."""
    source = read_source(case.root(Path()), case.target)
    with _project_copy(case) as workspace:
        baseline = _run_tests(case, workspace)
        total = _failing_total(case.runner, baseline)
        _apply(workspace, case.target, diff, source)
        patched = _run_tests(case, workspace)
    return Verification(
        case_id=case.id,
        source_hash=source_hash(source),
        diff_hash=source_hash(diff),
        image=case.image or IMAGE,
        baseline=baseline,
        patched=patched,
        verified=patched.exit_code == 0 and _passed_total(case.runner, patched) == total,
    )


def _failing_total(runner: str, baseline: CheckResult) -> int:
    """Count the tests of a baseline that failed as a test run, not as a broken setup."""
    output = baseline.output
    if runner == "pytest":
        failed = re.findall(r"(\d+) failed", output)
        passed = re.findall(r"(\d+) passed", output)
        total = int(failed[-1]) + int((passed or ["0"])[-1]) if failed else 0
    else:
        ran = re.findall(r"^Ran (\d+) tests?", output, re.MULTILINE)
        total = int(ran[-1]) if ran and "FAILED (" in output else 0
    if baseline.exit_code != 1 or total == 0:
        raise SandboxError("The project's tests did not fail cleanly before the patch.")
    return total


def _passed_total(runner: str, patched: CheckResult) -> int:
    """Count tests that ran and passed; skipped or missing tests do not count."""
    output = patched.output.rstrip()
    if runner == "pytest":
        passed = re.findall(r"(\d+) passed", output)
        return int(passed[-1]) if passed else 0
    ran = re.findall(r"^Ran (\d+) tests?", output, re.MULTILINE)
    return int(ran[-1]) if ran and output.endswith("OK") else 0


def run_checks(workspace: Path, module: str) -> CheckResult:
    """Run one unittest module without network, privileges, or a writable disk."""
    if os.getenv("AETHERFORGE_FIXED_RUNNER") == "1":
        # Already inside the dedicated, networkless runner container.
        command = [sys.executable, "-B", "-m", "unittest", "-v", module]
        return _run(command, workspace, None)
    return _run_container(workspace, ["unittest", "-v", module], IMAGE)


def _run_container(workspace: Path, tests: list[str], image: str) -> CheckResult:
    name = f"aetherforge-check-{uuid4().hex}"
    command = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=128m",
        "--cpus=1",
        "--pids-limit=32",
        "--mount",
        f"type=bind,src={workspace},dst=/case,readonly",
        "--workdir=/case",
        "--env=PYTHONPATH=/case:/case/src",
        image,
        "python",
        "-B",
        "-m",
        *tests,
    ]
    return _run(command, None, name)


def _run(command: list[str], cwd: Path | None, container: str | None) -> CheckResult:
    started = time.perf_counter()
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except subprocess.TimeoutExpired:
        if container is not None:
            subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=15)
        return CheckResult(
            TIMEOUT_EXIT_CODE, _elapsed(started), "The checks exceeded the time limit."
        )
    except OSError:
        raise SandboxError("The sandbox command is not available.") from None
    if container is not None and result.returncode in {125, 126, 127}:
        raise SandboxError("Docker could not start the restricted test container.")
    return CheckResult(
        result.returncode, _elapsed(started), (result.stdout + result.stderr)[-_OUTPUT_LIMIT:]
    )


def _elapsed(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
