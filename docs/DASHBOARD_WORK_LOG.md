# Local dashboard checkpoint — 23 December 2026

Added a local browser workspace at `/dashboard/` served by FastAPI. It connects existing repository, run, task, event, inspection evidence, proposal, test result, cancellation, and human review endpoints.

## Files

| File | Purpose |
| --- | --- |
| `apps/api/src/aetherforge_api/dashboard/index.html` | Accessible forms for objective submission and review, plus result panels. |
| `apps/api/src/aetherforge_api/dashboard/style.css` | Responsive layout, readable evidence panels, and keyboard focus indicators. |
| `apps/api/src/aetherforge_api/dashboard/app.js` | Same-origin API requests, five-second progress polling, run selection, error messages, cancellation, and review submission. Uses text rendering for repository content and patches. |
| `apps/api/src/aetherforge_api/main.py` | Serves the workspace and its assets under `/dashboard`. |
| `tests/unit/test_dashboard.py` | Checks that the workspace and assets are served, the browser policy is present, and missing assets return 404. |

## Running locally

Start PostgreSQL and apply migrations using the existing setup. Run `uv run uvicorn aetherforge_api.main:app --host 127.0.0.1 --port 8000`, then open `http://127.0.0.1:8000/dashboard/`. Start `uv run python -m aetherforge_api.worker` in another terminal. Existing repository and agent seeding is required.

The dashboard lists the latest 50 runs and first 100 events. It pauses polling while the browser tab is hidden. API errors appear in the status area. Evidence and diff text are inserted using `textContent`; the page's Content Security Policy restricts scripts, styles, and connections to the same origin.

## Verification

The initial dashboard checkpoint passed 184 tests. Follow-up Chromium desktop/mobile interaction tests and a live API empty-state visual check are now complete. They found and fixed review-comment carryover. The combined suite now passes 194 tests including the provider adapter tests. See [today's combined log](COMBINED_WORK_LOG_2026-12-23.md) for scope, results, and remaining verification.

## Remaining scope

This is a local demo UI using plain HTML, CSS, and JavaScript with no new runtime dependencies. It uses the configured demo identity and must not be exposed as an authenticated production application. The planned Next.js frontend remains a separate milestone. Review records a decision without merging or deploying code.

The broader project is not yet 80% complete: real model-driven planning and repair, independent automated review, durable worker recovery, production authentication/deployment, and fine-tuning remain substantial work. This checkpoint makes the existing workflow usable through a browser; it does not change those remaining requirements.
