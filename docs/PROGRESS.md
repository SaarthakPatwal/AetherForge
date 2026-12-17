# AetherForge Development Progress

**Last updated:** 2026-12-17

## Current status

- Current phase: Backend persistence and repository onboarding
- Current milestone: Trusted local repository allowlist
- Git branch: `main`
- Latest implementation commit: `f6f83ca` (`feat: add API health endpoints`); repository onboarding changes are prepared for commit
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `4961e3dbf33a` (`add demo owners and repositories`)

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools.
- Added project architecture, API, data model, security, deployment, evaluation, and development planning documents.
- Added framework-independent domain contracts for objectives, agents, tasks, assignments, results, evidence, review, run limits, events, tools, and model versions.
- Added backend dependencies: FastAPI, Pydantic, Pydantic Settings, SQLAlchemy, Alembic, Psycopg, and Uvicorn.
- Added a local PostgreSQL Compose service and private environment configuration. The host port is `5433` because another local PostgreSQL process uses `5432`.
- Added API settings, a SQLAlchemy engine, and a session factory.
- Added SQLAlchemy models and migrations for agent cards, users, and repositories.
- Added registry operations to register an agent, retrieve one by ID, list active agents by capability, and deactivate an agent. These operations flush changes but leave transaction commit or rollback to the caller.
- Added PostgreSQL-backed tests for registry registration, retrieval, active capability filtering, deactivation, blank capability validation, and unknown agent IDs. The test fixture rolls its transaction back after each test.
- Added read-only FastAPI endpoints to list active agents, optionally filter by capability, and retrieve an active agent by UUID. Missing or inactive agents return a structured 404; invalid inputs return a structured 422.
- Added `/health` liveness and `/health/ready` database-readiness endpoints with safe structured failure responses.
- Accepted and implemented the local demo repository boundary: only administrator-allowlisted public GitHub repositories identified by provider-assigned numeric IDs can be recorded. Clients use opaque AetherForge UUIDs; public self-registration, private repositories, and execution before sandbox readiness remain out of scope.
- Added an idempotent seed workflow that creates a local demo owner, synchronizes allowlisted repository metadata, and deactivates entries removed from configuration. It stores no URL, local path, or credential and does not clone or execute repository code.
- Added five PostgreSQL-backed tests covering seed creation, idempotent metadata updates, deactivation, invalid allowlists, and rejection of path fields.

## Current verification

- Database connection query returned `SELECT 1 -> 1`.
- Alembic reports revision `4961e3dbf33a (head)`; the migration creates `users` and `repositories`.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 89 passed.
- The local `.env` is ignored and was not included in the repository changes.

## Not started

- Repository listing and run endpoints
- Run persistence models
- Agent implementations, model gateway, orchestration, repository tools, and sandbox
- Fine-tuning, dashboard, deployment, and end-to-end evaluation

## Next

- Design run persistence tables around the existing domain contracts, then implement and test the migration before adding run APIs.
- Keep repository enrollment restricted to the trusted allowlist until authentication and provider authorization are in place.
