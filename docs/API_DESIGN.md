# API Design

**Status:** Agent discovery, health, repository catalog, run submission/history, task inspection, local planning, bounded read-only repository inspection, evidence retrieval, patch-proposal recording, and human review decisions are implemented. SSE streaming, patch application, and later run resources are planned.

## Conventions

- Prefix routes with `/api/v1`.
- Use JSON request and response bodies except for the SSE event endpoint.
- Use UUIDs for externally visible resource identifiers.
- Represent timestamps as UTC ISO 8601 values.
- Validate inputs with Pydantic and keep response schemas explicit.
- Return a consistent error shape with a stable code, safe message, and optional field details.
- Do not expose host filesystem paths, secrets, raw environment values, or internal stack traces.

## Operational health

- `GET /health` — liveness probe; confirms the API process is responding.
- `GET /health/ready` — readiness probe; returns ready only when PostgreSQL answers a simple query. Database errors are returned in the standard safe error shape.
- Health probes are operational endpoints and are not versioned under `/api/v1`.

## Initial resources

### Repository registration

- `POST /api/v1/repositories` — not enabled for public clients; a trusted seed/admin workflow registers only allowlisted public GitHub repository IDs.
- `GET /api/v1/repositories` — list repositories available to the controlled local demo identity.
- `GET /api/v1/repositories/{repository_id}` — retrieve safe metadata by AetherForge's opaque UUID.

The local demo allowlists GitHub's provider-assigned numeric repository IDs. Clients never submit GitHub URLs, local filesystem paths, or access tokens. Private repositories and hosted user ownership require a later GitHub App or OAuth authorization flow. Run requests accept only an opaque AetherForge repository UUID.

To seed local demo metadata, configure `AETHERFORGE_ALLOWED_GITHUB_REPOSITORIES` in the ignored `.env` as a JSON array, for example `[ {"provider_repo_id": "123456789", "display_name": "Example", "default_ref": "main"} ]`. From the repository root in PowerShell, set `$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"` and run `uv run python -m aetherforge_api.seed_repositories`. The command stores metadata only; it does not clone a repository or execute its code. An empty allowlist is rejected.

### Agent registry

- `GET /api/v1/agents` — list active agent cards; an optional `capability` query parameter filters the results.
- `GET /api/v1/agents/{agent_id}` — retrieve an active capability card and version. Missing or inactive agents return 404.
- Agent registration may initially be administrative or seed-data driven; do not expose unrestricted self-registration in the public MVP.

### Runs

- `POST /api/v1/runs` — submit an objective and bounded limits; returns `201` with the queued run and initial event.
- `GET /api/v1/runs` — list the controlled demo owner's recent runs with `limit` and `offset` pagination (maximum page size 100).
- `GET /api/v1/runs/{run_id}` — retrieve run status and summary.
- `GET /api/v1/runs/{run_id}/events` — return ordered persisted event summaries as JSON. A separate SSE streaming route remains planned.
- `GET /api/v1/runs/{run_id}/tasks` — list an owned run’s task details, required capabilities, dependency IDs, and assignment history pinned to agent versions.
- `GET /api/v1/runs/{run_id}/evidence` — list owner-scoped file/line references, summaries, hashes, and bounded metadata; source file contents are never returned.
- `POST /api/v1/runs/{run_id}/patch-proposals` — record a size- and path-validated unified diff for an assigned repair task at the run's pinned revision. It does not apply or execute the diff.
- `GET /api/v1/runs/{run_id}/patch-proposals` — list proposals and their full diff for the controlled run owner to inspect.
- `POST /api/v1/runs/{run_id}/review` — record the run owner's one-time `approve`, `reject`, or `investigate` decision after a proposal is recorded.
- `GET /api/v1/runs/{run_id}/review` — retrieve the owner's saved review decision.
- `GET /api/v1/runs/{run_id}/diff` — retrieve the proposed patch diff.
- `GET /api/v1/runs/{run_id}/tests` — retrieve baseline and patched test results.
- `POST /api/v1/runs/{run_id}/review` — record `approve`, `reject`, or `investigate` with a comment.
- `POST /api/v1/runs/{run_id}/cancel` — request cancellation of an active run.

There is intentionally no endpoint to merge, deploy, or push changes.

## Run submission contract

The implemented request contains:

- `repository_id`: previously allowlisted repository UUID.
- `objective`: nonblank task text, up to 10,000 characters.
- `limits`: positive runtime (at most 3,600 seconds), retries (0–5), and tool calls (1–100).

The server chooses the owner, run ID, objective ID, initial lifecycle state, workspace path, and agent assignments. Clients cannot choose owner IDs, internal filesystem paths, arbitrary shell commands, or tool authorization scopes.

## Run states

Proposed lifecycle states:

`queued → planning → executing → verifying → awaiting_review → completed`

Other terminal or recovery states include `failed`, `cancelled`, and `needs_investigation`. Every implemented transition records an event. The local worker implements `queued → planning → executing`; proposal recording moves an eligible run to `awaiting_review`. An owner decision moves it to `completed` (approve), `failed` (reject), or `needs_investigation` (investigate). Planning failures or unmatched capabilities also move the run to `needs_investigation`. Patch application and general repository test execution remain planned; the bundled pagination case has a controlled worker verifier and stored baseline/patched results.

## SSE event envelope

Each event includes an event ID/sequence, run ID, UTC timestamp, event type, and a typed payload. Events should report meaningful state changes such as `run.started`, `agent.recruited`, `task.updated`, `tool.completed`, `evidence.added`, `test.completed`, `review.required`, and `run.ended`. Do not stream secrets or unrestricted tool output.

## Authorization and errors

- Every repository and run lookup is scoped to the authenticated user or controlled demo identity.
- Review actions are accepted only for runs awaiting review.
- Repeated review submissions should be rejected or handled idempotently with a clear policy.
- Invalid input returns 422; unauthenticated/unauthorized access returns 401/403; missing resources return 404; conflicts in run state return 409; unexpected failures return a generic 500 response with a correlation ID.
- Rate limits and objective size limits are required for a hosted deployment.

## API verification plan

Agent discovery, repository catalog, run endpoints, planning, bounded repository inspection, evidence persistence/retrieval, patch-proposal validation and persistence, one-time human review, owner scoping, task dependencies, capability matching, and ordered events are covered by PostgreSQL-backed integration tests. Provider HTTP behavior is tested with a fake transport. The demo repository response intentionally omits the provider ID. Verify authentication boundaries, SSE reconnection behavior, and run cancellation as those features are implemented.


## Implemented cancellation

POST /api/v1/runs/{run_id}/cancel returns the cancelled RunResponse for the controlled owner. Repeating cancellation returns the same state without another event. Terminal runs return 409; unavailable or other-owner runs return 404. Unfinished tasks and assignments are cancelled in the same transaction. Existing results remain stored. In-flight HTTP reads are not forcibly interrupted.


## Incremental event history

GET /api/v1/runs/{run_id}/events accepts after_sequence (default 0, minimum 0) and limit (default 100, range 1-100). It returns the existing JSON event list in ascending sequence order, strictly after the cursor. Older clients now receive at most 100 records and must paginate to retrieve longer histories.

To poll, retain the last returned sequence and pass it as after_sequence on the next request. An empty list means no newer events are currently available, not that the run is finished. Check run status separately. Missing and other-owner runs return 404; invalid bounds return 422. This is incremental HTTP retrieval, not SSE streaming.

## Controlled test evidence

`GET /api/v1/runs/{run_id}/tests` returns saved baseline and patched execution records for the verified pagination fixture. Each record includes its phase, server-selected command profile, exit code, duration, bounded combined output, sandbox image digest, and creation time. The run lookup is owner-scoped; unknown and other-owner runs return 404. An empty list means no test evidence has been saved for that run. This endpoint does not accept a command from the client.

## Live run events

`GET /api/v1/runs/{run_id}/stream` serves Server-Sent Events for the controlled owner. It sends ordered `run-event` frames with the database sequence as the SSE ID and a JSON `RunEventResponse` payload. Clients can resume with `Last-Event-ID` or `after_sequence`; invalid or oversized cursors return 422. The server reads at most 100 events per database poll, emits keepalives, and releases each session before waiting. Unknown or other-owner runs return 404 before the stream begins. The local dashboard opens one stream for the selected run, refreshes its detail panels on an event, and retains periodic refresh as a fallback.
