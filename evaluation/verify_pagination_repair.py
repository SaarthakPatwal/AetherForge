"""Generate a pagination repair from examples and verify it against separate checks."""

import difflib
import hashlib
import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from verify_parser_repair import IMAGE, run_checks

CASE = Path(__file__).resolve().parent / "pagination_repair"
TARGET = "evaluation/pagination_repair/pages.py"


def generate_patch(source: str) -> str:
    examples = [(0, 4, 0), (4, 4, 1), (5, 4, 2)]
    candidates: list[tuple[str, Callable[[int, int], int]]] = [
        ("items // size", lambda n, d: n // d),
        ("items // size + 1", lambda n, d: n // d + 1),
        ("(items + size - 1) // size", lambda n, d: (n + d - 1) // d),
    ]
    for expression, compute in candidates:
        if all(compute(n, d) == expected for n, d, expected in examples):
            changed = source.replace("return items // size", f"return {expression}")
            diff = difflib.unified_diff(
                source.splitlines(True),
                changed.splitlines(True),
                fromfile=f"a/{TARGET}",
                tofile=f"b/{TARGET}",
            )
            return f"diff --git a/{TARGET} b/{TARGET}\n" + "".join(diff)
    raise ValueError("No candidate passed the examples.")


def main() -> None:
    source = (CASE / "pages.py").read_text()
    patch = generate_patch(source)
    with tempfile.TemporaryDirectory(prefix="aetherforge-pages-") as temporary:
        root = Path(temporary)
        target = root / TARGET
        target.parent.mkdir(parents=True)
        target.write_bytes(source.encode())
        (target.parent / "check_pages.py").write_bytes((CASE / "check_pages.py").read_bytes())
        baseline = run_checks(target.parent, "check_pages")
        subprocess.run(["git", "apply", "-"], cwd=root, input=patch.encode(), check=True)
        patched = run_checks(target.parent, "check_pages")
        if not (
            baseline["exit_code"] == 1
            and "FAIL: test_partial_page" in str(baseline["output"])
            and patched["exit_code"] == 0
            and "Ran 3 tests" in str(patched["output"])
        ):
            raise RuntimeError("Pagination repair did not pass verification.")
    print(
        json.dumps(
            {
                "fixture": "pagination_repair",
                "verified": True,
                "diff_sha256": hashlib.sha256(patch.encode()).hexdigest(),
                "diff": patch,
                "image": IMAGE,
                "baseline": baseline,
                "patched": patched,
                "source_hash": hashlib.sha256(source.encode()).hexdigest(),
            }
        )
    )


if __name__ == "__main__":
    main()
