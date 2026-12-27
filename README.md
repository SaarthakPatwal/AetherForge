# AetherForge

AetherForge is an AI-assisted engineering platform that discovers and coordinates specialized agents to investigate and repair authorized Python repositories.

The first release is a human-reviewed repair workflow: submit an objective, inspect evidence, propose a patch, run tests in an isolated environment, receive an independent review, and decide what happens next. AetherForge does not autonomously merge or deploy repository changes.

## Project status

The local API, PostgreSQL persistence, capability registry, worker, read-only repository inspection, controlled repair verification, advisory review, and browser dashboard are implemented. A synthetic risk demo recruits different four-agent teams and has read-only API routes. A small LoRA adapter was trained and tested for synthetic risk routing; it is not integrated into the runtime. General repository repair, authenticated risk runs, broader fine-tuning, and live deployment remain unfinished. Current progress is tracked in [docs/PROGRESS.md](docs/PROGRESS.md).

A separate [public portfolio demo](docs/PUBLIC_DEMO.md) is prepared for free hosting. It exposes only fictional risk cases and needs no database or model key. It has not been published yet.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): components, responsibilities, and end-to-end data flow.
- [API design](docs/API_DESIGN.md): initial HTTP and event-stream contracts.
- [Data model](docs/DATA_MODEL.md): proposed PostgreSQL entities and relationships.
- [Security](docs/SECURITY.md): repository, tool, sandbox, and human-review boundaries.
- [Deployment](docs/DEPLOYMENT.md): local and hosted deployment shape.
- [Evaluation](docs/EVALUATION.md): metrics, test evidence, and release gates.
- [Synthetic risk demo](docs/RISK_DEMO.md): local swarm replay, evidence boundaries, and limits.
- [Public portfolio demo](docs/PUBLIC_DEMO.md): isolated read-only image and hosting steps.
- [Decisions](docs/DECISIONS.md): accepted architecture decisions and deferred choices.
- [Development plan](docs/DEVELOPMENT_PLAN.md): one-month MVP milestones and acceptance criteria.
- [Progress](docs/PROGRESS.md): completed work, current status, and next step.

## Initial stack

- Python 3.14, `uv`, FastAPI, and Pydantic.
- PostgreSQL, SQLAlchemy 2.x, Alembic, and Psycopg.
- LangGraph is planned for bounded stateful orchestration; the current local planning flow uses a small Python worker and PostgreSQL row locking.
- A dependency-free HTML/JavaScript dashboard; Next.js, TypeScript, Tailwind CSS, and React Flow remain planned options for a richer interface.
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

Fine-tuning and a fully integrated enterprise-risk workflow remain later phases. The current synthetic risk demo is a separate, deterministic prototype.

## Development principles

- Work in small, reviewable milestones.
- Do not claim a feature works until it has been run and verified.
- Keep run outcomes connected to evidence.
- Never commit secrets or real `.env` files.
- Keep human approval before external writes, merges, or deployments.
- Record meaningful architecture changes in `docs/DECISIONS.md`.
