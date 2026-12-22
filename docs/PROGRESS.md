# AetherForge Development Progress

**Last updated:** 2026-12-22

## Current status

- Current phase: Agent-swarm workflow foundation
- Current milestone: Verified repair on a bundled Python fixture
- Git branch: `main`
- Previous implementation commit: `c8ce5bb` (`feat: claim queued runs for planning`)
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `b7e3c1d9a542` (`add one-time human review decisions`)

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools; documented architecture, security, API, evaluation, deployment, and milestone plans.
- Added framework-independent domain contracts for objectives, agent cards, tasks, dependencies, assignments, tool requests/results, run limits/events/state, and model versions.
- Added API settings, SQLAlchemy persistence models, Alembic migrations, local PostgreSQL, agent registry, allowlisted repository seeding, and health/repository/run/task endpoints.
- Added transaction-neutral persistence for runs, ordered run events, tasks, task dependencies, and version-pinned agent assignments.
- Added owner-scoped task inspection and a PostgreSQL polling worker that claims queued runs with `FOR UPDATE SKIP LOCKED`.
- Added a provider-independent `PlannerModel` protocol, validated `TaskPlan` contract, deterministic fake planner, idempotent demo-agent seeding, and stable capability matching.
- The worker persists planned tasks, dependency edges, and agent assignments as one transaction, then moves the run to `executing`. Unsupported capabilities and planner failures move the run to `needs_investigation` with safe event summaries.
- The worker now marks the inspection task running, reads a bounded snapshot from the allowlisted public GitHub repository, pins the run to the resolved commit SHA, and stores references, summaries, SHA-256 hashes, and limited metadata. It does not persist file contents or execute repository code.
- Added an owner-scoped `GET /api/v1/runs/{run_id}/evidence` endpoint and an `evidence` table with task/run integrity, validation checks, and a run/time index.
- Added owner-scoped patch proposal create/list endpoints. A proposal must match the run's pinned revision and an assigned repair task; API validation limits it to text changes in up to 20 safe existing files and 100,000 characters. PostgreSQL stores the proposal and a SHA-256 diff hash. No patch is applied or executed.
- Recording a proposal completes the assigned repair task and moves the run to `awaiting_review`. Added one-time approve/reject/investigate review recording and retrieval, with the decision, reviewer, comment, run transition, and ordered audit event stored transactionally.
- Added a local CLI worker: `uv run python -m aetherforge_api.worker`; `--once` processes at most one queued run. Seed local agents with `uv run python -m aetherforge_api.seed_agents`.
- Added PostgreSQL-backed tests covering API submission through worker planning, deterministic output, capability assignment, dependencies, failure handling, and domain plan validation.

## Current verification

- Ruff lint and format checks pass.
- Pyright reports zero errors, warnings, or information messages.
- Suite with the Docker acceptance case enabled: 182 passed.
- Alembic reports revision `b7e3c1d9a542 (head)` with no schema drift.
- The local `.env` remains ignored and was not included in repository changes.

## Checkpoint boundary

The local planning, inspection, proposal, and human-decision gate is complete after final verification: an API-submitted objective can become a recorded plan, capability-matched assignments, commit-pinned evidence, a bounded unapplied diff, and one owner decision. The planner is a deterministic fake and does not call a real model. The system does not apply patches or execute repository code. Sandboxed tests, independent automated review, and durable worker lease/recovery remain future work.

## Remaining milestones

- Coding/repair worker, isolated test runner, and test evidence.
- Independent reviewer, durable worker recovery, and remaining resource limits.
- SSE progress, dashboard, deployment, end-to-end evaluation, and security acceptance checks.
- Model fine-tuning remains a later research phase after collecting a measured baseline.

## Next

- Select and verify the isolated sandbox boundary before adding patch application or repository test execution.
- Keep repository enrollment allowlisted until authentication, provider authorization, and sandbox controls are verified.


## Cancellation checkpoint

- Added owner-scoped POST /api/v1/runs/{run_id}/cancel.
- Cancellation locks the run and atomically cancels unfinished tasks and assignments, records completion timestamps, and appends one audit event.
- Repeated cancellation is idempotent. Completed, failed, and investigation runs return a conflict; unknown or other-owner runs stay hidden.
- Completed tasks and evidence remain available. Existing state checks prevent cancelled runs from accepting worker results, proposals, or review decisions.
- Cancellation does not interrupt an HTTP read already in progress; its result cannot complete a cancelled run. Forced process interruption and worker leases remain future work.
- Verification: 175 tests passed; Ruff lint/format and Pyright clean.


## Worker deadline checkpoint

The worker starts a monotonic duration budget when it claims a run. It checks this budget after planning, before inspection, and after inspection (including provider failure paths). Late results are discarded. Active runs become failed with one run.timed_out event; unfinished tasks and assignments are cancelled atomically. Existing cancellation and final review states are preserved.

This is cooperative enforcement for one worker invocation, excluding queue wait and human review time. It cannot forcibly interrupt a blocked provider call. Durable leases, restart recovery, retry budgets, and tool-call accounting remain future work. No sandbox execution was added.

Verification: 178 tests passed, Ruff and Pyright clean. No new dependency or migration was required.


## Incremental event history checkpoint

Added bounded cursor reads to the event-history API. Clients fetch up to 100 ordered records and resume after the last sequence without retrieving older events again. Ownership is enforced on every page. Tests cover pagination, newly appended events, invalid limits, missing/other-owner runs, and HTTP behavior. Verification: 181 tests passed; Ruff and Pyright clean. Live SSE remains planned.

## Controlled repair verification

The local evaluation now reproduces a parser regression and verifies the stored fixture proposal in disposable Docker containers. See [the daily log](REPAIR_VERIFICATION_LOG.md) for results, scope, and replay instructions. General worker integration and independent model review remain open.

## Generated repair checkpoint

The worker now generates and verifies a second controlled repair before human review. See [the combined daily log](COMBINED_REPAIR_LOG_2026-12-22.md) for both cases, acceptance results, limitations and replay commands. Suite with both Docker cases enabled: 183 passed.
