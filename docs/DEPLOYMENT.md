# Deployment Plan

**Status:** The local Compose stack and optional VPS profile have been smoke-tested locally. The selected single-owner hosted demo plan is now [Vercel + Neon + GitHub Actions](ZERO_UPFRONT_DEPLOYMENT.md); hosted deployment remains unverified.

The implemented VPS Compose stack, secret setup, checks, and known limits are in [VPS_DEPLOYMENT.md](VPS_DEPLOYMENT.md). It binds the dashboard/API to the VPS loopback interface for access through an SSH tunnel. Do not expose this demo-identity API directly to the public internet.

## Deployment goals

Deploy a demonstrable MVP within the one-month target while keeping the API, worker, database, and untrusted test execution in separate trust boundaries. Public availability does not mean arbitrary repository execution is enabled.

## Local development

The local environment uses Docker Compose for PostgreSQL. The API and polling worker run as separate Python processes. The local controlled evaluation uses Docker containers; the VPS stack has a separate fixed-scope runner for the bundled pagination case. General repository execution remains future work. `.env` files remain local and untracked; `.env.example` contains only placeholder names and safe defaults. The worker uses a deterministic fake planner by default or an explicitly configured OpenAI planner and can inspect allowlisted public GitHub repositories read-only.

Start the local planning workflow from the project root after configuring `.env` and the trusted repository allowlist:

```powershell
$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
uv run python -m aetherforge_api.seed_repositories
uv run python -m aetherforge_api.seed_agents
uv run uvicorn aetherforge_api.main:app --reload
```

In another PowerShell window, start the worker with `uv run python -m aetherforge_api.worker`. Add `--once` to process at most one queued run and exit. Submit a run through the API docs at `/docs`; the worker records its deterministic plan, tasks, dependencies, agent assignments, and read-only repository evidence references. A validated patch proposal may then be recorded and a human review decision saved through the API; neither step applies or executes the diff.

## Hosted service shape

```mermaid
flowchart LR
    Browser[Browser] --> Web[Hosted Next.js app]
    Web --> API[HTTPS FastAPI service]
    API --> DB[(Managed PostgreSQL)]
    API --> Queue[Worker handoff]
    Queue --> Worker[Isolated run worker]
    Worker --> Model[Approved model provider]
    Worker --> Runner[Restricted test runner]
    Worker --> DB
```

The local handoff uses PostgreSQL polling and row-level `SKIP LOCKED`, so API requests do not run the workflow. The local worker currently has no retry lease or stale-claim recovery; choose and validate hosted queue/recovery behavior before deployment.

## MVP deployment boundary

- Require authenticated or otherwise controlled access.
- Start with an allowlisted demonstration repository or a tightly controlled repository onboarding flow.
- Keep test execution isolated from the API and database.
- Disable public arbitrary repository execution until the sandbox and permission gates in [SECURITY.md](SECURITY.md) are verified.
- Provide a clear demo path and known limitations.

## Release sequence

1. Run the app locally with a non-production database and fake model client.
2. Verify migrations, API health, worker behavior, event delivery, and sandbox restrictions.
3. Deploy a staging environment with separate secrets and a disposable database.
4. Run end-to-end and security acceptance checks on the controlled task set.
5. Deploy the demo/production environment, run a smoke check, and document rollback steps.

## Operational requirements

- HTTPS, managed secrets, database backups, health checks, and bounded logs.
- Database migrations run as a controlled release step, not improvised at app startup.
- Track API, worker, database, and sandbox health separately.
- Keep provider keys out of repository files and test containers.
- Define retention, deletion, resource quotas, and rollback before public use.
- Choose hosting only after confirming support for long-running workers and the required isolation model; compare cost and limits at selection time.


## Local worker duration enforcement

max_duration_seconds applies to the claimed planning/inspection invocation using a monotonic clock. Checks occur between stages and after provider returns or raises. A blocked call is not forcibly interrupted; it may exceed the deadline before returning, but its result is discarded. Restart recovery and durable leases are not yet implemented. Queue wait and human review time are excluded.
