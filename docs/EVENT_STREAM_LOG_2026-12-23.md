# AetherForge live event checkpoint — 23 December 2026

The local dashboard now listens for run events over Server-Sent Events (SSE). When the worker records an event, the browser refreshes the selected run's tasks, evidence, patch, tests, and status. A five-second refresh remains available if the stream disconnects.

| Changed file | What it does |
| --- | --- |
| `apps/api/src/aetherforge_api/api/routes/event_stream.py` | New owner-scoped `GET /api/v1/runs/{run_id}/stream` endpoint. Reads up to 100 stored events per poll, sends each as an SSE frame, supports reconnect cursors and keepalives, and closes database sessions between polls. |
| `apps/api/src/aetherforge_api/main.py` | Registers the event-stream route. |
| `apps/api/src/aetherforge_api/dashboard/app.js` | Opens one `EventSource` for the selected run, refreshes on new events, and closes the previous stream when selection changes or the run finishes. |
| `tests/unit/test_event_stream.py` | Checks safe JSON framing, cursor resumption, and rejection of malformed/oversized `Last-Event-ID` values. |
| `docs/API_DESIGN.md`, `docs/PROGRESS.md` | Document the new contract and checkpoint. |

Verification: Ruff and Pyright passed. The complete suite with Chromium browser and Docker repair cases enabled passed **202 tests**. This is live delivery of events that the existing worker already records. It does not make generic code repair, independent review, production authentication, deployment, or fine-tuning complete.

The full-project completion request remains open. Deployment target and model provider choices have been requested because the hosted security boundary and remaining agent integrations depend on them. The current local demo identity must not be treated as production authentication.
