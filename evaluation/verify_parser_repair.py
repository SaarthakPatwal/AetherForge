"""Replay the bundled parser repair and emit machine-readable verification evidence."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

FIXTURE = Path(__file__).resolve().parent / "parser_repair"
IMAGE = "python@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76"


def run_checks(workspace: Path, module: str = "check_parser") -> dict[str, object]:
    if os.getenv("AETHERFORGE_FIXED_RUNNER") == "1":
        started = time.perf_counter()
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", module],
            cwd=workspace,
            capture_output=True,
            timeout=30,
            text=True,
            check=False,
        )
        return {
            "exit_code": result.returncode,
            "duration_ms": round((time.perf_counter() - started) * 1000),
            "output": (result.stdout + result.stderr)[-4096:],
        }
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
    started = time.perf_counter()
    try:
        result = subprocess.run(command, capture_output=True, timeout=30, text=True)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)
        raise
    return {
        "exit_code": result.returncode,
        "duration_ms": round((time.perf_counter() - started) * 1000),
        "output": (result.stdout + result.stderr)[-4096:],
    }


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="aetherforge-case-") as temporary:
        workspace = Path(temporary)
        for filename in ("parser.py", "check_parser.py"):
            (workspace / filename).write_bytes((FIXTURE / filename).read_text().encode())
        patch = (FIXTURE / "proposal.diff").read_text().encode()
        if sys.argv[1:] == ["--proposal-stdin"]:
            submitted = sys.stdin.buffer.read(len(patch) + 1)
            if submitted != patch:
                raise ValueError("The submitted diff must match the bundled fixture proposal.")
            patch = submitted
        elif sys.argv[1:]:
            raise ValueError("Supported option: --proposal-stdin")
        baseline = run_checks(workspace)
        subprocess.run(["git", "apply", "--check", "-"], cwd=workspace, input=patch, check=True)
        subprocess.run(["git", "apply", "-"], cwd=workspace, input=patch, check=True)
        patched = run_checks(workspace)
        verified = (
            baseline["exit_code"] == 1
            and "ERROR: test_whitespace_only_input" in str(baseline["output"])
            and "FAILED (errors=1)" in str(baseline["output"])
            and patched["exit_code"] == 0
            and "Ran 4 tests" in str(patched["output"])
        )
        print(
            json.dumps(
                {
                    "fixture": "parser_repair",
                    "image": IMAGE,
                    "diff_sha256": hashlib.sha256(patch).hexdigest(),
                    "baseline": baseline,
                    "patched": patched,
                    "verified": verified,
                },
                indent=2,
            )
        )
        return 0 if verified else 1


if __name__ == "__main__":
    sys.exit(main())
