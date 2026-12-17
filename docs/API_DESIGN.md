# API Design

**Status:** Agent discovery, operational health, and read-only local repository catalog endpoints are implemented; run resources remain planned.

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

- `POST /api/v1/runs` — submit a repository repair objective and run limits; returns the run ID and initial state.
- `GET /api/v1/runs` — list the current user's recent runs with pagination.
- `GET /api/v1/runs/{run_id}` — retrieve run status and summary.
- `GET /api/v1/runs/{run_id}/events` — stream progress as Server-Sent Events.
- `GET /api/v1/runs/{run_id}/tasks` — list planned/delegated tasks and status.
- `GET /api/v1/runs/{run_id}/evidence` — list evidence references and findings.
- `GET /api/v1/runs/{run_id}/diff` — retrieve the proposed patch diff.
- `GET /api/v1/runs/{run_id}/tests` — retrieve baseline and patched test results.
- `POST /api/v1/runs/{run_id}/review` — record `approve`, `reject`, or `investigate` with a comment.
- `POST /api/v1/runs/{run_id}/cancel` — request cancellation of an active run.

There is intentionally no endpoint to merge, deploy, or push changes.

## Run submission contract (conceptual)

The request contains:

- `repository_id`: previously registered repository identifier.
- `objective`: user task, subject to length limits.
- `limits`: maximum duration, retry count, and tool/test execution budget.

The server chooses the run ID, lifecycle state, workspace path, and agent assignments. Clients cannot choose internal filesystem paths, arbitrary shell commands, or tool authorization scopes.

## Run states

Proposed lifecycle states:

`queued → planning → executing → verifying → awaiting_review → completed`

Other terminal or recovery states include `failed`, `cancelled`, and `needs_investigation`. Every state transition records an event. The exact state machine will be represented as typed domain contracts before implementation.

## SSE event envelope

Each event includes an event ID/sequence, run ID, UTC timestamp, event type, and a typed payload. Events should report meaningful state changes such as `run.started`, `agent.recruited`, `task.updated`, `tool.completed`, `evidence.added`, `test.completed`, `review.required`, and `run.ended`. Do not stream secrets or unrestricted tool output.

## Authorization and errors

- Every repository and run lookup is scoped to the authenticated user or controlled demo identity.
- Review actions are accepted only for runs awaiting review.
- Repeated review submissions should be rejected or handled idempotently with a clear policy.
- Invalid input returns 422; unauthenticated/unauthorized access returns 401/403; missing resources return 404; conflicts in run state return 409; unexpected failures return a generic 500 response with a correlation ID.
- Rate limits and objective size limits are required for a hosted deployment.

## API verification plan

Agent discovery and repository catalog success responses, filters, owner scoping, missing/inactive records, and invalid IDs are covered by integration tests. The demo repository response intentionally omits the provider ID. Verify authentication boundaries, state conflicts, SSE reconnection behavior, and run cancellation as those endpoints are implemented.
