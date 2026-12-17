# AetherForge Development Progress

**Last updated:** 2026-12-17

## Current status

- Current phase: Backend persistence and agent registry
- Current milestone: Read-only agent discovery API
- Git branch: `main`
- Latest pushed commit: `41ced8e` (`test: cover agent registry operations`)
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `120faa731732` (`create agent cards table`)
- Current working changes: Agent discovery routes, schemas, route tests, and HTTPX test dependency; not committed yet

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools.
- Added project architecture, API, data model, security, deployment, evaluation, and development planning documents.
- Added framework-independent domain contracts for objectives, agents, tasks, assignments, results, evidence, review, run limits, events, tools, and model versions.
- Added backend dependencies: FastAPI, Pydantic, Pydantic Settings, SQLAlchemy, Alembic, Psycopg, and Uvicorn.
- Added a local PostgreSQL Compose service and private environment configuration. The host port is `5433` because another local PostgreSQL process uses `5432`.
- Added API settings, a SQLAlchemy engine, and a session factory.
- Added the SQLAlchemy declarative base and `agent_cards` ORM model.
- Configured Alembic, generated the initial `agent_cards` migration, applied it, and verified the database tables and current revision.
- Added registry operations to register an agent, retrieve one by ID, list active agents by capability, and deactivate an agent. These operations flush changes but leave transaction commit or rollback to the caller.
- Added PostgreSQL-backed tests for registry registration, retrieval, active capability filtering, deactivation, blank capability validation, and unknown agent IDs. The test fixture rolls its transaction back after each test.
- Added read-only FastAPI endpoints to list active agents, optionally filter by capability, and retrieve an active agent by UUID. Missing or inactive agents return a structured 404; invalid inputs return a structured 422.
- Added API integration tests for the agent routes and `httpx2` as the FastAPI test client dependency.

## Current verification

- Database connection query returned `SELECT 1 -> 1`.
- Alembic reports revision `120faa731732 (head)`.
- PostgreSQL contains `agent_cards` and `alembic_version` tables.
- Ruff lint and formatting checks pass; Pyright reports zero errors, warnings, and information messages.
- Full pytest suite: 82 passed.

## Not started

- FastAPI routes for agent registration; public self-registration remains intentionally unavailable.
- Repository registration and run endpoints
- Agent implementations, model gateway, orchestration, repository tools, and sandbox
- Dashboard, deployment, and end-to-end evaluation

## Next

- Add repository registration and run endpoints after defining their persistence contracts.
- Keep the registry service transaction-neutral; API or worker boundaries own commit and rollback.
