# Combined daily log — 22 December 2026

## Parser regression: replay a supplied proposal

The parser treated whitespace differently from empty input. We added a small repository fixture, four behavioral checks, and a one-line proposal. An API acceptance case submitted the diff, read it back from PostgreSQL, and matched its SHA-256 against the bytes verified in Docker. The baseline passed three checks. The patched version passed four.

## Pagination regression: generate and verify a proposal automatically

With the objective "Repair pagination for partial pages", the worker inspects the source and checks that evaluation/pagination_repair/pages.py matches the bundled fixture. The deterministic repair agent tries three integer formulas against examples, selects ceiling division, and generates a unified diff from the before and after source. The baseline loses the last partial page. The chosen formula also handles counts above the exact precision of ordinary floating point.

The worker invokes the verifier, which runs a separate set of checks before and after applying the generated diff in a temporary copy. Two of three checks passed before repair and three of three afterward. The worker records the proposal, diff hash and verification event transactionally, then the run is available for human review. Failure to verify an active run sends it to investigation. The same restricted Docker profile serves both cases.

| Files added or extended today | Responsibility |
| --- | --- |
| evaluation/parser_repair/{parser.py,check_parser.py,proposal.diff} | Bundled parser bug, behavioral checks and supplied repair. |
| evaluation/verify_parser_repair.py | Parser replay and shared pinned Docker test runner. |
| evaluation/pagination_repair/{pages.py,check_pages.py} | Second bug and independent behavioral checks. |
| evaluation/verify_pagination_repair.py | Candidate selection, diff generation, baseline and patched verification. |
| apps/api/src/aetherforge_api/{pagination_agent.py,worker.py} | Connect the controlled case to inspection, persistence, human review and audit events. |
| tests/integration/api/test_fixture_repair.py | Exercises both cases through FastAPI and PostgreSQL with local fixture readers and real Docker execution. |
| evaluation/render_report.py and the parser_report and pagination_report JSON/HTML files | Store machine-readable evidence and generate browser-readable reports. |
| docs/PROGRESS.md and docs/REPAIR_VERIFICATION_LOG.md | Track the milestone and first fixture instructions. |

## Reproduce

From the repository root in PowerShell, with Docker Desktop running:

    docker pull python@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
    docker compose up -d --wait postgres
    uv run alembic upgrade head
    $env:AETHERFORGE_DOCKER_CASE = '1'
    uv run pytest -q tests/integration/api/test_fixture_repair.py

The full suite passed 183 tests with Docker enabled. Both acceptance cases passed again after report generation was updated. Ruff and Pyright passed. Reports in evaluation/ record standalone replays. The integration cases use rollback-only database transactions.

This meets the agreed halfway demonstration: a second controlled objective reaches a verified, generated proposal automatically. The 50% figure is a planning estimate. General model-driven patch generation, independent automated review, hosted isolation, deployment, fine-tuning, and the enterprise demonstration remain ahead.

## Follow-up: keep test results with each verified run

The two Docker checks previously existed as verifier output only. This follow-up makes the pagination run’s baseline and patched results durable and readable through the API. That means the human review screen can retrieve what was tested after the worker has finished, rather than relying only on a short event summary.

### Files added

| File | Purpose |
| --- | --- |
| `apps/api/src/aetherforge_api/models/test_execution.py` | SQLAlchemy table definition for one test phase, including exit code, duration, bounded output, and the pinned sandbox image. Database constraints reject invalid phase names, negative durations, oversized output, and blank command profiles. |
| `apps/api/src/aetherforge_api/test_execution_store.py` | Loads results for one run and orders the baseline before the patched result. |
| `apps/api/src/aetherforge_api/schemas/test_execution.py` | Pydantic response validation for data returned to API clients. |
| `apps/api/src/aetherforge_api/api/routes/test_executions.py` | Owner-scoped `GET /api/v1/runs/{run_id}/tests` endpoint. It does not let callers choose or execute commands. |
| `apps/api/migrations/versions/c8e14b9a37fd_add_test_executions.py` | Creates the PostgreSQL table, constraints, foreign key, and lookup index. |

### Files updated

| File | Change |
| --- | --- |
| `apps/api/src/aetherforge_api/models/__init__.py` | Registers the model with the API’s model package. |
| `apps/api/src/aetherforge_api/main.py` | Makes the test-evidence route available in FastAPI. |
| `apps/api/src/aetherforge_api/pagination_agent.py` | Writes baseline and patched records in the same transaction as the proposal and verification event. |
| `evaluation/verify_parser_repair.py` | Measures each isolated Docker test duration and includes it in structured verifier output; the pagination verifier uses this shared runner. |
| `tests/integration/api/test_fixture_repair.py` | Confirms both saved phases, their expected exit codes, durations, and pinned image through the public API. |
| `docs/DATA_MODEL.md`, `docs/API_DESIGN.md`, `docs/PROGRESS.md` | Record the implemented table, endpoint, security boundary, and checkpoint status. |

### What the verification established

- `uv run ruff check --fix apps/api/src apps/api/migrations packages/aetherforge_core/src tests evaluation` — clean.
- `uv run ruff format apps/api/src apps/api/migrations packages/aetherforge_core/src tests evaluation` — formatting applied; final pass reported all 137 files unchanged.
- `uv run pyright apps/api/src apps/api/migrations packages/aetherforge_core/src tests evaluation` — 0 errors, warnings, or information messages.
- With `$env:AETHERFORGE_DOCKER_CASE = '1'`, `uv run pytest -q` — **183 passed**. This includes the PostgreSQL-backed API and real isolated Docker acceptance cases.
- `uv run alembic upgrade head` applied `c8e14b9a37fd`; `uv run alembic check` reported **No new upgrade operations detected**.

The full run caught and fixed a nondeterministic ordering assumption: two results can share a timestamp, so the API now explicitly sorts baseline first. It also caught an ORM/migration index mismatch, which was fixed before the schema check passed.

### How this fits the project

An objective can be planned, inspected, assigned, and turned into a bounded proposal. For the pagination fixture, the worker generates a patch, tests the unchanged baseline and patched copy in restricted Docker, then saves both results together with the proposal and audit event. The reviewer can retrieve those results while deciding what happens next. The database records verifiable evidence, while the app keeps command selection on the server.

This remains a controlled demonstration, not a general code repair service. The deterministic planner and repair logic only cover bundled scenarios; independent automated review, a production dashboard, model fine-tuning, generalized sandbox policy, deployment, and broader security evaluation remain unfinished. Estimated progress is about **60% of the backend repair-workflow MVP**; the larger full vision is less complete. These are planning estimates, not measured completion scores.
