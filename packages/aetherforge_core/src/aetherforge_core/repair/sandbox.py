"""Run a case's held-out checks before and after a patch, in a locked-down container."""

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from aetherforge_core.repair.cases import RepairCase, read_source, source_hash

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
        applied = subprocess.run(
            ["git", "apply", f"--include={case.target}", "-"],
            cwd=workspace,
            input=diff.encode("utf-8"),
            capture_output=True,
            timeout=15,
            check=False,
        )
        if applied.returncode != 0 or target.read_bytes() == source.encode("utf-8"):
            raise ValueError("The diff does not apply to the approved target file.")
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


def run_checks(workspace: Path, module: str) -> CheckResult:
    """Run one unittest module without network, privileges, or a writable disk."""
    if os.getenv("AETHERFORGE_FIXED_RUNNER") == "1":
        # Already inside the dedicated, networkless runner container.
        command = [sys.executable, "-B", "-m", "unittest", "-v", module]
        return _run(command, workspace, None)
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
        IMAGE,
        "python",
        "-B",
        "-m",
        "unittest",
        "-v",
        module,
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
