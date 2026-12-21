# Combined daily log: cancellation and worker deadlines

## Completed work

Added owner cancellation through POST /api/v1/runs/{run_id}/cancel. Cancellation updates the run, unfinished tasks, assignments, timestamps, and one audit event in one transaction. Repeated requests are idempotent. Completed evidence remains stored; other owners cannot cancel the run.

Added enforcement of the stored max_duration_seconds budget for the local planning/inspection worker. A monotonic clock tracks elapsed time from claim. Results arriving after the deadline are discarded; active runs fail with a run.timed_out event and outstanding work is cancelled. Timeout handling preserves cancellation and final decisions.

## New files today

- apps/api/src/aetherforge_api/cancellation.py: transactional cancellation and task/assignment cleanup.
- apps/api/src/aetherforge_api/api/routes/cancellation.py: owner cancellation HTTP endpoint.
- apps/api/src/aetherforge_api/runtime_limits.py: atomic timeout transition and unfinished-work cleanup.
- docs/CANCELLATION_WORK_LOG.md: cancellation implementation log.
- docs/TODAY_WORK_LOG.md: this combined daily log.

## Updated files

- main.py registers cancellation.
- worker.py checks the duration budget around planning and inspection; an injectable clock makes deadline tests deterministic.
- tests/integration/api/test_planning.py tests cancellation ownership, terminal states, repeat requests, queue exclusion, assignment cleanup, deadline boundaries, discarded late results, and cancellation precedence.
- API_DESIGN.md, DEPLOYMENT.md, and PROGRESS.md describe actual behavior and remaining work.

## Technology and verification

FastAPI handles HTTP requests. SQLAlchemy transactions and PostgreSQL row locks coordinate state changes. Monotonic time measures elapsed duration without wall-clock adjustments. pytest uses controlled clocks rather than sleeps. Docker Compose supplies local PostgreSQL. Ruff checks style/formatting and Pyright checks types.

Final suite: 178 passed. Ruff lint/format and Pyright passed. Existing database fields and statuses were reused, so no dependency or migration was added.

## Limits and next work

Cancellation and deadlines protect stored workflow state; they do not forcibly stop a provider HTTP call already in progress. The budget covers one claimed worker invocation, not queue waiting or human review. Durable leases, restart recovery, tool-call budgets, real model-driven repair, and isolated repository test execution remain unfinished. The separate pre-existing docs/project-learning folder was left untouched.
