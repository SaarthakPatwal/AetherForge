# AetherForge Architecture

## Purpose

AetherForge coordinates specialized AI agents to investigate and repair authorized
Python repositories. The first release will propose changes and supporting evidence
for human review. It will not autonomously merge or deploy changes.

## Initial users and task

Initial users are students, individual developers, and software teams. A user provides
an authorized repository and an objective, such as fixing a bug and adding a regression
test.

## System overview

```mermaid
flowchart TD
    U[Developer] --> W[Next.js web interface]
    W --> A[FastAPI backend]
    A --> O[Bounded swarm orchestrator]
    O <--> R[Agent registry]
    O --> P[Planner agent]
    O --> C[Repository and coding agent]
    O --> T[Testing agent]
    O --> V[Independent reviewer agent]
    C --> X[Controlled repository tools]
    T --> S[Isolated test sandbox]
    X --> Repo[Temporary repository working copy]
    S --> Repo
    O --> DB[(PostgreSQL run and audit data)]
    R --> DB
    A --> DB
    O --> H[Human review]
    H --> W
```

## Main components

- **Web interface:** accepts a task, shows agent activity and evidence, and presents
  the proposed diff and human review controls.
- **FastAPI backend:** validates requests, creates runs, exposes run status and results,
  and records human review decisions.
- **Swarm orchestrator:** plans and delegates bounded tasks, handles state and retries,
  collects evidence, pauses for human review, and terminates the temporary swarm.
- **Agent registry:** stores structured capability cards and selects eligible agents
  using capability and authorization filters.
- **Agents:** begin with Planner, Repository/Coding, Testing, and Reviewer roles.
  The reviewer operates independently from the coding agent.
- **Repository tools:** provide scoped repository inspection and patch operations.
  Agents do not receive unrestricted host access.
- **Test sandbox:** executes repository tests in an isolated, resource-limited
  environment.
- **PostgreSQL:** stores run state, agent metadata, events, evidence references, and
  review decisions.

## Task data flow

1. The developer submits an objective and an authorized repository.
2. The backend validates the request and creates a run with configured limits.
3. The orchestrator identifies required capabilities and asks the registry for eligible
   agents.
4. The Planner creates tasks, dependencies, and completion criteria.
5. Repository tools inspect a temporary working copy and return file-based evidence.
6. The coding agent proposes a patch; the testing agent selects or proposes regression
   tests and runs them in the sandbox.
7. The Reviewer independently examines the diagnosis, patch, and test evidence.
8. The backend presents the diff, results, evidence, and unresolved issues for human
   review.
9. The human approves, rejects, or requests further investigation.
10. The system records the run history and terminates the temporary swarm.

## AI and model design

Agents will call models through a provider-independent `LLMClient` interface. The
initial implementation will use one real provider and a deterministic fake provider
for tests. Fine-tuning and adapter serving are later research work, after the core
repair workflow and evaluation are established.

Model output is not evidence by itself. Important conclusions must be tied to
repository references, tool results, diffs, test output, or reviewer findings.

## Initial technology direction

- Python 3.14 and `uv`
- FastAPI and Pydantic
- LangGraph for bounded orchestration
- SQLAlchemy, Alembic, and PostgreSQL for persistence
- Next.js, TypeScript, Tailwind CSS, and React Flow for the web interface
- Server-Sent Events for initial live updates
- Docker for isolated test execution and local development

We will add a technology only when its responsibility is needed. Detailed API
contracts, database tables, authorization rules, and deployment configuration must be
designed before their implementation milestones.

## Safety and human control

- Operate only on repositories the user is authorized to provide.
- Restrict repository access to approved tools and a temporary working copy.
- Run repository code in an isolated sandbox with resource and time limits.
- Keep the coding agent from approving its own patch.
- Require human review before any external write, merge, or deployment.
- Preserve an auditable record of decisions, tools, evidence, and outcomes.

## Deployment direction

The first development and demonstration setup will run locally using Docker Compose,
with the web interface, API, PostgreSQL, and test sandbox components. A public
deployment will be designed after local integration and security requirements are
validated.