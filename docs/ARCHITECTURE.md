# AetherForge Architecture

**Status:** Approved direction; implementation details remain subject to milestone review.

## Purpose and scope

AetherForge coordinates specialized AI agents to investigate and repair authorized Python repositories. The first release presents a proposed patch, test evidence, and an independent review for a human decision. It does not autonomously merge or deploy changes.

The one-month goal is a deployable, bounded MVP demonstrating one end-to-end repair workflow. It is not a claim that the platform is production-hardened for arbitrary users or arbitrary untrusted repositories. See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) and [SECURITY.md](SECURITY.md).

## Users and initial use case

Initial users are students, individual developers, and software teams working with Python repositories. A user registers an authorized repository and submits an objective such as fixing a bug and adding a regression test.

## System overview

```mermaid
flowchart TD
    U[Developer] --> W[Next.js dashboard]
    W --> A[FastAPI API]
    A --> DB[(PostgreSQL)]
    A --> Q[PostgreSQL queued-run polling]
    Q --> O[Bounded orchestrator]
    O <--> R[Agent registry]
    O --> P[Planner]
    O --> C[Repository and coding agent]
    O --> T[Testing agent]
    O --> V[Independent reviewer]
    C --> X[Controlled repository tools]
    T --> S[Isolated test runner]
    X --> Repo[Temporary working copy]
    S --> Repo
    O --> DB
    R --> DB
    A --> E[SSE run event stream]
    E --> W
    W --> H[Human review]
    H --> A
```

The local worker polls PostgreSQL for queued runs and claims one with `FOR UPDATE SKIP LOCKED`. The API request does not remain open during planning. After planning, the worker performs bounded read-only inspection through GitHub's API using the allowlisted numeric repository ID, pins the result to a commit SHA, and stores evidence references and hashes. A validated proposal can be recorded against that revision and an assigned repair task for human inspection. The owner then records one review decision. Source code is not executed, and proposals are not applied or published. Hosted queue technology and recovery leases remain deferred until deployment requirements are measured.

## Component responsibilities

- **Web dashboard:** repository selection, objective submission, run progress, recruited agents, patch diff, test evidence, unresolved concerns, and review controls.
- **FastAPI API:** request validation, authorization, run lifecycle endpoints, result delivery, and review-decision recording.
- **Run worker and orchestrator:** the local worker polls and claims runs, generates a deterministic plan, and persists tasks and agent assignments. Retries, checkpoints, cancellation, human pauses, and recovery remain planned.
- **Agent registry:** structured capability cards, schema and permission checks, availability filtering, and explainable selection decisions.
- **Agents:** Planner, Repository/Coding, Testing, and Reviewer. The reviewer must independently assess the coder's output.
- **Repository tools:** scoped tree/search/read/status/diff and patch operations against an approved temporary working copy.
- **Test runner:** executes selected tests with resource, time, filesystem, and network restrictions.
- **Model gateway:** the provider-independent `PlannerModel` protocol currently uses a deterministic fake. A live model provider and coding/review model adapters remain future work.
- **PostgreSQL:** durable records for repositories, agent cards, runs, tasks, evidence references, test executions, and review decisions.

## Run lifecycle and data flow

1. The user selects a registered repository and submits an objective plus run limits.
2. The API validates authorization and input, creates a run, and returns its ID.
3. A worker claims the run and records the transition to planning.
4. The planner returns a validated task plan; the local development model is deterministic and provider-independent.
5. The registry selects active, available agents matching each task capability; tasks, dependencies, assignments, and the transition to executing are persisted together.
6. Repository tools inspect a temporary working copy and return source references.
7. The coding agent proposes a patch. The Testing agent records baseline results and runs relevant tests against the patched copy.
8. The Reviewer checks the diagnosis, diff, test evidence, contradictions, and unresolved risks independently.
9. The API makes the result available to the dashboard; SSE streams status and event updates.
10. A human approves, rejects, or requests further investigation. Approval records a decision; it does not itself merge or deploy.
11. The system stores the audit history and cleans up temporary resources according to retention policy.

## Data and evidence

PostgreSQL stores canonical run state and metadata. Large logs and artifacts are stored as bounded artifacts, with hashes and references recorded in PostgreSQL. Important findings point to repository evidence, tool output, a diff, a test result, or reviewer analysis. A model response alone is not verification.

See [DATA_MODEL.md](DATA_MODEL.md) for proposed entities and [API_DESIGN.md](API_DESIGN.md) for the initial API surface.

## AI and ML design

Agents use provider-independent model calls and typed inputs/outputs. A fake model client provides deterministic behavior for tests. The first release uses inference and orchestration; it does not require model training. Fine-tuning is a later research phase after a baseline evaluation set exists. See [EVALUATION.md](EVALUATION.md).

## Technology choices

- **Python 3.14 and `uv`:** primary runtime and reproducible environment management.
- **FastAPI and Pydantic:** typed HTTP boundary and request/response validation.
- **SQLAlchemy 2.x and Psycopg:** Python persistence layer and PostgreSQL driver; SQL concepts remain explicit and are reviewed during development.
- **Alembic:** versioned database schema migrations.
- **PostgreSQL:** relational run history and audit records, with JSONB for appropriate structured payloads.
- **LangGraph:** bounded stateful workflow orchestration.
- **Next.js, TypeScript, Tailwind CSS, React Flow:** dashboard and swarm visualization.
- **SSE:** one-way run progress updates; use WebSockets only if a demonstrated bidirectional requirement appears.
- **Docker:** local service packaging and a separately restricted test-runner environment.

## Quality attributes

- **Bounded:** each run has time, retry, and execution limits.
- **Auditable:** important transitions, tool calls, evidence, model versions, and human decisions are recorded.
- **Reproducible:** repository revision, configuration, model version, test command, and outputs are retained as appropriate.
- **Modular:** domain contracts do not depend on FastAPI, SQLAlchemy, or a model vendor.
- **Explainable:** selection and outcome records point to criteria and evidence.
- **Human-controlled:** external writes, merges, and deployments remain outside the automated run.

## Deliberately deferred

Fine-tuning, financial-risk agents, broad multi-language repair, semantic agent discovery, multi-adapter serving, Kubernetes, and large-scale multi-tenant execution are not required for the first deployed MVP.
