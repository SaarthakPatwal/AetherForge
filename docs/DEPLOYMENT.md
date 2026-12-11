# Deployment Plan

**Status:** Target design; hosting vendor and production settings are not selected.

## Deployment goals

Deploy a demonstrable MVP within the one-month target while keeping the API, worker, database, and untrusted test execution in separate trust boundaries. Public availability does not mean arbitrary repository execution is enabled.

## Local development

The planned local environment uses Docker Compose for PostgreSQL and application services. The web application, API, worker, and test runner have separate responsibilities. `.env` files remain local and untracked; `.env.example` contains only placeholder names and safe defaults.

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

The worker handoff technology is deliberately undecided until the first run workflow needs durable execution and retry behavior. Do not run long agent workflows inside a request handler or rely on an in-memory queue for durable hosted runs.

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
