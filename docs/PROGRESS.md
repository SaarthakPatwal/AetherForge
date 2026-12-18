# AetherForge Development Progress

**Last updated:** 2026-12-18

## Current status

- Current phase: Backend persistence and API foundation
- Current milestone: Initial run API
- Git branch: `main`
- Latest completed implementation commit: `36d3e43` (`feat: add transaction-safe run persistence`); run API changes are prepared for commit
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `1df4fede3a87` (`add objective identifier to runs`)

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools.
- Added project architecture, API, data model, security, deployment, evaluation, and development planning documents.
- Added framework-independent domain contracts for objectives, agents, tasks, assignments, results, evidence, review, run limits, events, tools, and model versions.
- Added backend dependencies: FastAPI, Pydantic, Pydantic Settings, SQLAlchemy, Alembic, Psycopg, and Uvicorn.
- Added a local PostgreSQL Compose service and private environment configuration. The host port is `5433` because another local PostgreSQL process uses `5432`.
- Added API settings, a SQLAlchemy engine, and a session factory.
- Added SQLAlchemy models and migrations for agent cards, users, repositories, runs, and run events.
- Added agent registry operations and read-only discovery routes, plus liveness and database-readiness endpoints.
- Added trusted allowlist seeding and read-only repository catalog routes. These use opaque AetherForge UUIDs and do not accept arbitrary paths or clone repository content.
- Added transaction-neutral run persistence operations for creating and retrieving runs and appending ordered events.
- Added `POST /api/v1/runs`, paginated `GET /api/v1/runs`, `GET /api/v1/runs/{run_id}`, and JSON `GET /api/v1/runs/{run_id}/events` routes for the controlled local demo identity.
- Run submissions validate bounded limits and objective text, resolve the owner from server configuration, require an active owned repository, and return a safe 404 for unavailable repositories.
- The API commits successful run submissions at its transaction boundary. The run-store operations remain transaction-neutral for worker reuse.
- Added PostgreSQL-backed API tests for submission, initial events, pagination, owner scoping, invalid requests, and ordered event retrieval.

## Current verification

- Alembic reports revision `1df4fede3a87 (head)` and `alembic check` reports no schema drift.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 120 passed.
- The local `.env` is ignored and was not included in repository changes.

## Not started

- SSE streaming, lifecycle transition enforcement, and worker processing
- Task, assignment, evidence, test execution, patch, and review persistence
- Agent implementations, model gateway, orchestration, repository tools, and sandbox
- Fine-tuning, dashboard, deployment, and end-to-end evaluation

## Next

- Add task and assignment persistence around the existing domain contracts so a queued run can be planned as bounded agent work.
- Keep repository enrollment restricted to the trusted allowlist until authentication and provider authorization are in place.
