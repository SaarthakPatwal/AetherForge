# AetherForge Development Progress

**Last updated:** 2026-12-18

## Current status

- Current phase: Backend persistence and repository onboarding
- Current milestone: Transaction-neutral run persistence operations
- Git branch: `main`
- Latest completed implementation commit: `799f03d` (`feat: add run persistence models`); run-store changes are prepared for commit
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `1df4fede3a87` (`add objective identifier to runs`), following the run and event schema migration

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
- Added transaction-neutral `create_run`, `get_run`, `append_run_event`, and `list_run_events` operations.
- Run creation verifies the owner and repository are active and related, persists the Objective UUID and bounded RunLimits, and records the initial `run.queued` event.
- Event appends lock the parent run row while assigning the next sequence, preserving per-run ordering under concurrent writers. A unique database constraint remains the final guard.
- The persistence operations flush but never commit; the API or worker transaction boundary owns commit and rollback.
- Added PostgreSQL integration tests for run state, objective IDs, owner/repository matching, active repository checks, owner-scoped reads, event ordering, and transaction behavior.

## Current verification

- Alembic reports revision `1df4fede3a87 (head)` and `alembic check` reports no schema drift.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 111 passed.
- The local `.env` is ignored and was not included in repository changes.

## Not started

- Run API request/response schemas and routes
- Task, evidence, test execution, patch, and review persistence
- Agent implementations, model gateway, orchestration, repository tools, and sandbox
- Fine-tuning, dashboard, deployment, and end-to-end evaluation

## Next

- Add run API schemas and routes using the persistence operations, with the controlled demo identity, repository ownership checks, and clear error responses.
- Keep repository enrollment restricted to the trusted allowlist until authentication and provider authorization are in place.
