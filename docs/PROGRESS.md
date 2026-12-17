# AetherForge Development Progress

**Last updated:** 2026-12-17

## Current status

- Current phase: Backend persistence and repository onboarding
- Current milestone: Run and run-event persistence
- Git branch: `main`
- Latest completed implementation commit: `d51afae` (`feat: add read-only repository catalog API`); run persistence changes are prepared for commit
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `bfc12e042528` (`add run and run event persistence`)

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools.
- Added project architecture, API, data model, security, deployment, evaluation, and development planning documents.
- Added framework-independent domain contracts for objectives, agents, tasks, assignments, results, evidence, review, run limits, events, tools, and model versions.
- Added backend dependencies: FastAPI, Pydantic, Pydantic Settings, SQLAlchemy, Alembic, Psycopg, and Uvicorn.
- Added a local PostgreSQL Compose service and private environment configuration. The host port is `5433` because another local PostgreSQL process uses `5432`.
- Added API settings, a SQLAlchemy engine, and a session factory.
- Added SQLAlchemy models and migrations for agent cards, users, repositories, runs, and run events.
- Added agent registry operations and read-only discovery routes, plus liveness and database-readiness endpoints.
- Added the trusted demo repository allowlist seed workflow and read-only repository catalog routes. These use opaque AetherForge UUIDs and never accept arbitrary paths or clone repository content.
- Added `RunRecord` with owner/repository IDs, objective, lifecycle status, bounded execution limits, and timestamps.
- Added `RunEventRecord` with a per-run ordered sequence, event type, concise summary, and occurrence timestamp.
- Added a composite foreign key so PostgreSQL rejects a run that pairs one owner's ID with another owner's repository.
- Added database constraints for valid statuses, nonblank objectives and event text, positive execution limits, nonnegative retry limits, and unique positive event sequences.
- Kept run persistence separate from API routes; no run submission or execution endpoint exists yet.

## Current verification

- Alembic reports revision `bfc12e042528 (head)`.
- `alembic check` reports no schema drift.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 105 passed.
- The local `.env` is ignored and was not included in repository changes.

## Not started

- Transaction-neutral run creation, retrieval, and event persistence operations
- Run API endpoints
- Task, evidence, test execution, patch, and review persistence
- Agent implementations, model gateway, orchestration, repository tools, and sandbox
- Fine-tuning, dashboard, deployment, and end-to-end evaluation

## Next

- Add transaction-neutral database operations for creating and retrieving runs and appending run events; then test ordering, ownership scoping, and lifecycle updates before exposing run API routes.
- Keep repository enrollment restricted to the trusted allowlist until authentication and provider authorization are in place.
