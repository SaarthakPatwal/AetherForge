# AetherForge Development Progress

**Last updated:** 2026-12-17

## Current status

- Current phase: Backend persistence and repository onboarding
- Current milestone: Read-only repository catalog API
- Git branch: `main`
- Latest completed implementation commit: `ee3b15c` (`feat: add allowlisted repository onboarding`); repository API changes are prepared for commit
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
- Added agent registry operations and PostgreSQL-backed tests for registration, retrieval, capability filtering, deactivation, and invalid lookups.
- Added read-only FastAPI endpoints to list active agents, optionally filter by capability, and retrieve an active agent by UUID.
- Added `/health` liveness and `/health/ready` database-readiness endpoints with safe structured failure responses.
- Accepted and implemented the local demo repository boundary: only administrator-allowlisted public GitHub repositories identified by provider-assigned numeric IDs can be recorded. Clients use opaque AetherForge UUIDs; public self-registration, private repositories, and execution before sandbox readiness remain out of scope.
- Added an idempotent seed workflow that creates the local demo owner, synchronizes allowlisted metadata, and deactivates entries removed from configuration. It stores no URL, local path, or credential and does not clone or execute repository code.
- Added read-only `GET /api/v1/repositories` and `GET /api/v1/repositories/{repository_id}` endpoints. Both are scoped to the configured local demo owner and active records; responses omit provider IDs and expose only AetherForge UUIDs and safe display metadata.
- Added PostgreSQL-backed route tests for owner scoping, inactive/missing records, response field safety, and invalid UUID handling.

## Current verification

- Alembic reports revision `4961e3dbf33a (head)`.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 93 passed.
- The local `.env` is ignored and was not included in repository changes.

## Not started

- Run persistence models and API endpoints
- Agent implementations, model gateway, orchestration, repository tools, and sandbox
- Fine-tuning, dashboard, deployment, and end-to-end evaluation

## Next

- Design run persistence tables around the existing domain contracts, then implement and test the migration before adding run APIs.
- Keep repository enrollment restricted to the trusted allowlist until authentication and provider authorization are in place.
