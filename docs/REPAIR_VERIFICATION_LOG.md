# AetherForge daily log — 22 December 2026

A stored proposal now has reproducible before-and-after execution evidence for the bundled parser regression. A whitespace-only count caused a ValueError. The patch trims the input before applying the existing default of zero. Three of four checks passed before the change. All four passed afterward.

| File | Purpose |
| --- | --- |
| evaluation/parser_repair/parser.py | Original parser exhibiting the bug. |
| evaluation/parser_repair/check_parser.py | Checks empty, blank, signed and invalid inputs using unittest. |
| evaluation/parser_repair/proposal.diff | Reviewed one-line candidate change. |
| evaluation/verify_parser_repair.py | Copies fixture files into a temporary directory, runs baseline checks, checks and applies the patch there, reruns checks, and emits JSON evidence. |
| tests/integration/api/test_fixture_repair.py | Exercises FastAPI submission, deterministic planning, fixture inspection, PostgreSQL proposal retrieval and Docker replay. Compares the stored and verified diff hashes. Uses an isolated transaction and a fixture reader. |
| evaluation/render_report.py | Turns the JSON execution record into a portable HTML page. |
| evaluation/parser_report.json and evaluation/parser_report.html | Saved machine-readable and human-readable results of a local replay. |
| docs/PROGRESS.md and this log | Track the checkpoint and how to reproduce it. |

Docker ran each phase as a non-root user with a read-only root and fixture mount, no network, dropped capabilities and CPU, memory, process and timeout limits. The runner accepts only the bundled proposal. This demonstrates one reviewed fixture. General sandbox execution, automatic repair generation, independent AI review, deployment and fine-tuning are outstanding.

## Replay from the repository root in PowerShell

    docker pull python@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
    python evaluation/verify_parser_repair.py
    docker compose up -d --wait postgres
    $env:AETHERFORGE_DOCKER_CASE = '1'
    uv run pytest -q

Verification on this checkout: 182 tests passed with the opt-in case enabled. Ruff lint, formatting and Pyright passed. Open evaluation/parser_report.html to inspect the saved example. The report records the image digest, diff hash, exit codes and test output.
