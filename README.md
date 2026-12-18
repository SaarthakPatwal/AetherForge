# AetherForge

AetherForge is an AI-assisted engineering platform that discovers and coordinates specialized agents to investigate and repair authorized Python repositories.

The first release is a human-reviewed repair workflow: submit an objective, inspect evidence, propose a patch, run tests in an isolated environment, receive an independent review, and decide what happens next. AetherForge does not autonomously merge or deploy repository changes.

## Project status

The repository foundation, API, PostgreSQL persistence, agent registry, and deterministic local planning worker are implemented. The worker records a task plan and capability-matched assignments; repository inspection, code changes, sandboxed testing, review UI, and deployment remain future milestones. Current progress is tracked in [docs/PROGRESS.md](docs/PROGRESS.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md): components, responsibilities, and end-to-end data flow.
- [API design](docs/API_DESIGN.md): initial HTTP and event-stream contracts.
- [Data model](docs/DATA_MODEL.md): proposed PostgreSQL entities and relationships.
- [Security](docs/SECURITY.md): repository, tool, sandbox, and human-review boundaries.
- [Deployment](docs/DEPLOYMENT.md): local and hosted deployment shape.
- [Evaluation](docs/EVALUATION.md): metrics, test evidence, and release gates.
- [Decisions](docs/DECISIONS.md): accepted architecture decisions and deferred choices.
- [Development plan](docs/DEVELOPMENT_PLAN.md): one-month MVP milestones and acceptance criteria.
- [Progress](docs/PROGRESS.md): completed work, current status, and next step.

## Initial stack

- Python 3.14, `uv`, FastAPI, and Pydantic.
- PostgreSQL, SQLAlchemy 2.x, Alembic, and Psycopg.
- LangGraph is planned for bounded stateful orchestration; the current local planning flow uses a small Python worker and PostgreSQL row locking.
- Next.js, TypeScript, Tailwind CSS, and React Flow for the dashboard.
- Server-Sent Events for initial live progress updates.
- Docker for local services and isolated test execution.
- Ruff, Pyright, and pytest for code quality and testing.

The API schemas (Pydantic) and persistence models (SQLAlchemy) will be separate. SQL remains part of the design and learning goals: queries, constraints, joins, transactions, and migrations will be reviewed explicitly.

## Planned repository layout

This is the intended organization, not a request to create empty directories now. Add a directory when its first real responsibility is implemented.

```text
AetherForge/
├── apps/
│   ├── api/                 # FastAPI application
│   └── web/                 # Next.js dashboard
├── packages/
│   └── aetherforge_core/    # Domain contracts, registry, orchestration, tools
├── sandbox/                 # Restricted test runner image and policies
├── evaluation/              # Curated repair tasks and reports
├── tests/                   # Unit, integration, security, end-to-end tests
├── infra/                   # Container and CI configuration
├── docs/                    # Project design and progress records
├── pyproject.toml
├── uv.lock
├── .python-version
└── README.md
```

Fine-tuning and enterprise-risk demonstration work are later phases, after the repair workflow has a measured baseline.

## Development principles

- Work in small, reviewable milestones.
- Do not claim a feature works until it has been run and verified.
- Keep run outcomes connected to evidence.
- Never commit secrets or real `.env` files.
- Keep human approval before external writes, merges, or deployments.
- Record meaningful architecture changes in `docs/DECISIONS.md`.
