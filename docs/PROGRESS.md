# AetherForge Development Progress

**Last updated:** 2026-12-18

## Current status

- Current phase: Agent-swarm workflow foundation
- Current milestone: Durable queued-run claim for worker orchestration
- Git branch: `main`
- Previous milestone commit: `c91512b` (`feat: add run task inspection endpoint`); queued-run claim is implemented and verified in the current working tree
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `5ce003801216` (`add task and assignment persistence`)

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools.
- Added project architecture, API, data model, security, deployment, evaluation, and development planning documents.
- Added framework-independent domain contracts for objectives, agents, tasks, assignments, results, evidence, review, run limits, events, tools, and model versions.
- Added backend dependencies: FastAPI, Pydantic, Pydantic Settings, SQLAlchemy, Alembic, Psycopg, and Uvicorn.
- Added a local PostgreSQL Compose service and private environment configuration. The host port is `5433` because another local PostgreSQL process uses `5432`.
- Added API settings, a SQLAlchemy engine, and a session factory.
- Added SQLAlchemy models and migrations for agent cards, users, repositories, runs, run events, tasks, task assignments, and task dependencies.
- Added agent registry operations and discovery routes, health endpoints, trusted repository allowlisting and seeding, and owner-scoped repository catalog routes.
- Added transaction-neutral run persistence operations, initial run API routes, and a worker claim operation that atomically transitions the oldest queued run to planning and records a run event. Worker claims use PostgreSQL row locks with `SKIP LOCKED`; the caller owns commit or rollback.
- Added transaction-neutral task operations to create and list run tasks, add a dependency, and assign the task to an agent version.
- Added an owner-scoped `GET /api/v1/runs/{run_id}/tasks` endpoint that returns task details, dependency IDs, and assignment history pinned to agent versions; unknown or other-owner runs return 404.
- Task creation verifies the task objective matches the owned run. Dependency insertion checks the graph to prevent multi-task cycles and is idempotent for an existing edge.
- Agent assignment requires a pending task, an active and available agent version, and a match for every required task capability. Successful operations append concise run events.
- Task mutations lock the run row where needed, reject terminal runs, flush but never commit, and leave transaction completion to the caller.
- Added PostgreSQL integration tests for run ownership, dependency integrity and cycle detection, agent capability matching, assignment uniqueness, terminal-state checks, and event creation.

## Current verification

- Alembic reports revision `5ce003801216 (head)` and `alembic check` reports no schema drift.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 140 passed, including the queued-run claim integration test.
- The local `.env` is ignored and was not included in repository changes.

## Not started

- Planner generation, task dispatch, worker recovery, and queue integration
- Evidence, test execution, patch, and review persistence
- SSE streaming, repository tools, and sandbox
- Fine-tuning, dashboard, deployment, and end-to-end evaluation

## Next

- Add owner-scoped task routes to inspect a run’s tasks, dependencies, and assignments, then begin planning/worker orchestration around queued runs.
- Keep repository enrollment restricted to the trusted allowlist until authentication and provider authorization are in place.
