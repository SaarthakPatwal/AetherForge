# Combined work log — 23 December 2026

## What we achieved

Built a local dashboard, tested it in Chromium, fixed review-state handling, and connected the worker to an optional real OpenAI planner. The default development workflow still works without a paid provider.

## Files added today

| File | What it contains and why it exists |
| --- | --- |
| `apps/api/src/aetherforge_api/dashboard/index.html` | Forms and panels for submitting objectives, selecting runs, reading evidence and patches, cancellation, and human review. |
| `apps/api/src/aetherforge_api/dashboard/style.css` | Responsive desktop/mobile layout and keyboard focus styling. |
| `apps/api/src/aetherforge_api/dashboard/app.js` | Browser API requests, progress polling, safe text rendering, and submission/review actions. |
| `tests/unit/test_dashboard.py` | Checks that FastAPI serves the page and assets with its browser policy. |
| `tests/browser/test_dashboard_browser.py` | Real Chromium interactions at desktop and mobile widths using controlled API responses. Covers submission, evidence, review, cancellation, empty repositories, server errors, text injection, and overflow. |
| `apps/api/src/aetherforge_api/model_planner.py` | OpenAI SDK adapter, structured response validation, conversion to existing domain tasks, and provider selection. |
| `tests/unit/test_model_planner.py` | Exercises the actual SDK parser with simulated HTTP responses for success, refusal, incomplete output, invalid data, rate limits, and timeout; also checks configuration and blank text. |
| `docs/DASHBOARD_WORK_LOG.md` | Earlier dashboard milestone and setup notes. |
| `docs/MODEL_INTEGRATION.md` | Provider configuration, data sent, limits, scope, and live-verification instructions. |
| This log | Combined record of both today's dashboard implementation and follow-up testing/model work. |

## Existing files changed

`main.py` mounts the dashboard. `settings.py` adds provider/model selection and a secret API key field. `worker.py` builds the configured planner through the existing interface. `.env.example` documents non-secret configuration. `pyproject.toml` and `uv.lock` include the official OpenAI SDK and Playwright development dependency. `docs/PROGRESS.md` records the checkpoint.

## Browser findings and fixes

Both desktop and mobile tests reproduced a bug: a review comment remained when switching to a new run. Selecting a run now clears the comment and decision, clears old evidence, and disables actions while loading. A mutation guard prevents polling from re-enabling review/cancel buttons during a pending request. Requests have a timeout, and non-JSON server failures now display a readable error.

The real local FastAPI dashboard was also opened in Chromium. Its current demo identity had no enrolled repositories or runs; the page correctly displayed the empty state and disabled creation. A full-page screenshot was visually inspected. No JavaScript errors occurred. Full action tests used deterministic API responses, while the Python integration suite separately exercised PostgreSQL and Docker. The native desktop/browser helpers could not start because their configured working directory was invalid; Playwright provided the browser verification.

## Model integration and how it connects

Objective → configured planner → validated inspection/repair/review tasks → existing capability matching and worker → evidence/proposal/test records → browser review.

The new provider can call OpenAI when explicitly configured. The model supplies task wording; the application retains control over IDs, roles, dependencies, permissions, and execution. API failures are handled by the worker's existing investigation path. Requests use structured output, bounded output tokens, a timeout, and no automatic retries.

No API key is configured locally. Therefore, real provider access and live model quality are **not yet verified**. This milestone adds real model planning support; it does not make the controlled repair generator an LLM, implement fine-tuning, or finish the full agent swarm.

## Technologies and checks

| Technology | Use today |
| --- | --- |
| FastAPI | Serves the dashboard and existing workflow endpoints. |
| HTML/CSS/JavaScript | Local user interface, responsive layout, and API interactions. |
| Playwright + Chromium | Runs real browser interaction checks on desktop/mobile viewports. |
| OpenAI SDK | Makes provider requests and parses Structured Outputs. |
| Pydantic | Validates model task descriptions and protects secret representation. |
| pytest | Runs browser, provider, domain, API, PostgreSQL, and Docker checks. |
| Ruff / Pyright | Formatting, lint, and static type checks. |
| uv / Git | Reproducible dependencies and versioned implementation/logs. |

Full suite with `AETHERFORGE_BROWSER_TESTS=1` and `AETHERFORGE_DOCKER_CASE=1`: **194 passed**. Pyright reported zero errors/warnings. JavaScript syntax checking passed. The provider tests use mock HTTP responses and make no paid API requests.

## Replay

```powershell
uv run playwright install chromium
$env:AETHERFORGE_BROWSER_TESTS = "1"
$env:AETHERFORGE_DOCKER_CASE = "1"
uv run pytest -q
```

The full suite also requires the configured local PostgreSQL service, applied migrations, and the existing pinned Docker evaluation image. To open the app:

```powershell
$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
uv run uvicorn aetherforge_api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/dashboard/`. Run the worker separately when processing queued objectives.

## Remaining work

Live provider evaluation, general model-generated repair, independent automated review, durable worker recovery, production authentication/frontend/deployment, and fine-tuning remain. Today's checkpoint improves usability and adds the first real provider adapter; it does not establish 80% completion of the full project vision.

## VPS and OpenAI deployment follow-up

The deployment target is now Docker Compose on one VPS, with OpenAI as the model provider. Added `Dockerfile.api`, `compose.vps.yaml`, `.dockerignore`, and `.env.vps.example`. The image installs only locked runtime dependencies and runs the application as a nonroot user. Compose starts PostgreSQL, applies migrations, then starts the API and OpenAI-configured worker. The API binds to VPS loopback for SSH-tunnel access. PostgreSQL has no host port; the OpenAI secret is mounted only into the worker.

`settings.py` now reads PostgreSQL and OpenAI credentials from mounted files, while `database.py` uses the protected password value. `.gitignore` excludes the real VPS environment and `secrets/` directory. `tests/unit/test_secret_file_settings.py` checks secret-file precedence, missing-file failure, and hidden values in settings output. The detailed setup and limitations are in [VPS_DEPLOYMENT.md](VPS_DEPLOYMENT.md).

The isolated local smoke test used a separate Compose project and dummy secrets. It built the image, applied migration `c8e14b9a37fd`, reached API readiness, returned HTTP 200 for the dashboard, and confirmed the OpenAI secret was present only in the worker. The first network layout blocked the host loopback port; adding a separate API front network fixed it. The API and worker then passed readiness checks with read-only filesystems and dropped capabilities. The disposable containers, volume, networks, and dummy files were removed afterward.

**Final verification for this follow-up:** 205 tests passed with browser and Docker cases enabled; Ruff lint/format and Pyright passed. An actual VPS and usable OpenAI key are still needed for remote and live-provider verification. The hosted sandbox runner and production authentication/TLS remain unfinished, so this is a private deployment foundation rather than the complete project.

### Hosted fixed-runner follow-up

Added `Dockerfile.runner`, `evaluation/fixed_runner.py`, and a separate `runner` service/network to the VPS Compose stack. It accepts only the bundled pagination fixture's source hash, runs the known checks in a disposable `/tmp` workspace, and returns bounded baseline/patched evidence. The worker calls it through an internal URL and verifies the fixture name, report flag, source hash, diff hash, and exit codes before saving a proposal. The API image now includes the fixed fixture source for comparison. No Docker socket, database secret, or OpenAI key is given to the runner.

The worker-to-runner smoke check returned baseline exit **1** and patched exit **0**, and confirmed the runner had no application secrets. `tests/unit/test_fixed_runner.py` rejects a wrong source hash and accepts the known one. The full browser/Docker/Python suite passed **206 tests**, and Ruff/Pyright were clean. This runner covers one controlled demonstration task; general model-generated repair and arbitrary repository testing remain open.
