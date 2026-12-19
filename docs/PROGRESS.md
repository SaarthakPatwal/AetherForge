# AetherForge Development Progress

**Last updated:** 2026-12-19

## Current status

- Current phase: Agent-swarm workflow foundation
- Current milestone: Bounded read-only repository inspection and evidence checkpoint
- Git branch: `main`
- Previous implementation commit: `c8ce5bb` (`feat: claim queued runs for planning`)
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `8d4b1a7f2c90` (`add evidence records`)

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
- Added a local CLI worker: `uv run python -m aetherforge_api.worker`; `--once` processes at most one queued run. Seed local agents with `uv run python -m aetherforge_api.seed_agents`.
- Added PostgreSQL-backed tests covering API submission through worker planning, deterministic output, capability assignment, dependencies, failure handling, and domain plan validation.

## Current verification

- Ruff lint and format checks pass.
- Pyright reports zero errors, warnings, or information messages.
- PostgreSQL integration and unit suite: 155 passed.
- Alembic reports revision `8d4b1a7f2c90 (head)` with no schema drift.
- The local `.env` remains ignored and was not included in repository changes.

## Checkpoint boundary

The local planning and inspection gate is complete: an API-submitted objective can become a recorded plan, capability-matched assignments, and evidence references pinned to a repository commit. The planner is a deterministic fake and does not call a real model. The inspector is read-only; no code is executed or modified. Repair, sandboxed tests, patch proposals, independent review, and durable worker lease/recovery remain future work.

## Remaining milestones

- Coding/repair worker, patch proposal, isolated test runner, and test evidence.
- Independent reviewer, human review decisions, cancellation, and robust recovery/limits.
- SSE progress, dashboard, deployment, end-to-end evaluation, and security acceptance checks.
- Model fine-tuning remains a later research phase after collecting a measured baseline.

## Next

- Implement the isolated repair worker and patch proposal after selecting the sandbox boundary.
- Keep repository enrollment allowlisted until authentication, provider authorization, and sandbox controls are verified.
