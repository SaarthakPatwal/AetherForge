# Architecture Decisions

This file records choices that affect multiple parts of AetherForge. Revisit a decision when requirements or evidence change; record the reason and migration impact.

## ADR-001: Modular monorepo

- **Status:** Accepted
- **Decision:** Keep the API, web app, shared core, sandbox, tests, infrastructure, and documentation in one repository, adding directories when real responsibilities are implemented.
- **Reason:** The first release is a coordinated application developed by a small team; one repository simplifies local development and version alignment.
- **Consequence:** Keep dependency boundaries clear so the shared domain does not depend on web or persistence frameworks.

## ADR-002: Python backend and FastAPI

- **Status:** Accepted
- **Decision:** Use Python 3.14, FastAPI, and Pydantic for the backend.
- **Reason:** Aligns with the Python-first agent runtime and supports typed request/response validation.
- **Consequence:** Verify dependency support in the lockfile before adding each package.

## ADR-003: SQLAlchemy, PostgreSQL, and Alembic

- **Status:** Accepted
- **Decision:** Use PostgreSQL for durable data, SQLAlchemy 2.x for Python database access, Psycopg as the driver, and Alembic for schema migrations.
- **Reason:** AetherForge has related entities and durable run history; SQLAlchemy is useful industry experience and supports both ORM and Core usage.
- **Learning requirement:** Learn SQL directly alongside SQLAlchemy. Inspect generated SQL; understand constraints, indexes, joins, transactions, and migration scripts. Keep complex queries explicit where readability benefits.
- **Consequence:** API schemas and persistence models stay separate. Do not treat ORM models as the public API contract.

## ADR-004: Separate Pydantic API contracts from database models

- **Status:** Accepted
- **Decision:** Use Pydantic models for validated inputs/outputs and SQLAlchemy models for database persistence.
- **Reason:** The API's public data shape should not be coupled to the database schema.
- **Consequence:** Map between API/domain objects and persistence records at explicit service boundaries.

## ADR-005: Provider-independent model gateway

- **Status:** Accepted
- **Decision:** Planning depends on the provider-independent `PlannerModel` protocol. Use a deterministic fake for the local planning checkpoint; add a real provider only after a baseline and cost/security requirements are defined.
- **Reason:** Supports testing and limits provider coupling.
- **Consequence:** Store provider/model identifiers and prompt versions with run records; do not claim fine-tuning in the MVP.

## ADR-006: Four initial executable agent roles

- **Status:** Accepted
- **Decision:** Start with Planner, Repository/Coding, Testing, and Reviewer roles.
- **Reason:** Covers the first repair workflow while keeping the first delivery bounded.
- **Consequence:** The Reviewer must independently assess the agent proposing the patch.

## ADR-007: Human review before external writes

- **Status:** Accepted
- **Decision:** The system proposes changes and evidence, then pauses for approve/reject/investigate. It does not autonomously merge or deploy.
- **Reason:** Human oversight is required for code changes and repository actions.
- **Consequence:** Review decisions are auditable and distinct from patch generation.

## ADR-008: SSE for initial progress updates

- **Status:** Accepted
- **Decision:** Use Server-Sent Events for one-way progress updates from API to browser.
- **Reason:** The initial interface needs server-to-client updates; review actions use regular HTTP requests.
- **Consequence:** Consider WebSockets only if bidirectional streaming becomes necessary.

## ADR-009: One-month deployable MVP target

- **Status:** Accepted as a delivery target, not a guarantee
- **Decision:** Prioritize a deployed end-to-end Python repair workflow with controlled access, audit records, a patch, test evidence, independent review, and a human decision.
- **Reason:** Demonstrate the core value within the user's target timeline.
- **Consequence:** Defer fine-tuning, financial-risk scenarios, unrestricted repository execution, and advanced marketplace ranking.

## ADR-010: Allowlisted public repositories for the local demo

- **Status:** Accepted for the local MVP demo
- **Decision:** Initially support only public GitHub repositories that an administrator has explicitly allowlisted by GitHub's provider-assigned numeric repository ID. API clients use an AetherForge repository UUID after registration; they do not submit provider URLs, arbitrary host paths, or credentials.
- **Reason:** This supports a controlled end-to-end demo while user authentication and provider authorization are deferred.
- **Consequence:** Public self-registration is unavailable. Repository registration is performed by a trusted seed/admin workflow that verifies the allowlist. Private repositories require a later GitHub App or OAuth integration with credentials held in secret management. Repository code execution remains gated on the isolated sandbox milestone.

## ADR-011: PostgreSQL polling for the local worker

- **Status:** Accepted for the local planning checkpoint
- **Decision:** The local worker claims queued runs from PostgreSQL using row-level `FOR UPDATE SKIP LOCKED`; the API does not hold a request open while planning runs.
- **Reason:** PostgreSQL already stores canonical run state, so the first worker can run without another queue service.
- **Consequence:** The local worker has no lease or stale-claim recovery. Select hosted queue, retry, and recovery behavior before deployment.

## ADR-012: Read-only GitHub inspection and evidence retention

- **Status:** Accepted for the local MVP checkpoint
- **Decision:** Inspect only administrator-allowlisted public repositories by numeric GitHub ID through the HTTPS API. Resolve and record an immutable commit SHA. Persist file/line references, concise summaries, SHA-256 hashes, and bounded metadata; do not persist source text or execute repository code.
- **Reason:** Evidence should be traceable to the inspected revision while limiting stored repository content and keeping this milestone read-only.
- **Consequence:** Repository code execution, patching, and private-repository access remain separate milestones requiring sandboxing and provider authorization.

## ADR-013: Store patch proposals before enabling patch application

- **Status:** Accepted for the local MVP checkpoint
- **Decision:** Store bounded unified diffs only when their base matches the run's inspected revision and they belong to an assigned repair task. Reject unsafe paths and binary or rename changes. Keep proposals unapplied and expose them for human inspection.
- **Reason:** The workflow needs an auditable proposal boundary before adding code-writing tools or a test sandbox.
- **Consequence:** This milestone records proposals; it does not generate diffs, modify a repository, or run tests.

## ADR-014: One human review decision per run

- **Status:** Accepted for the local MVP checkpoint
- **Decision:** After a patch proposal moves a run to `awaiting_review`, the active run owner can record one `approve`, `reject`, or `investigate` decision with a bounded comment. Keep the decision immutable and update the run to its corresponding final state.
- **Reason:** The repair workflow must preserve a visible human decision boundary and an audit record.
- **Consequence:** Approval changes AetherForge's recorded state only; patch application and external repository writes remain separate features.

## ADR-015: Split-cloud hosting for the single-owner controlled demo

- **Status:** Superseded by ADR-016; retained as a future option.
- **Decision:** Host the existing FastAPI application and bundled dashboards on Vercel, PostgreSQL on Neon, a one-run worker as a Cloud Run Job, and the fixed pagination runner as a private Cloud Run service. Gate the web entrypoint with one shared demo login. Run the setup job and worker job explicitly. See [CLOUD_DEPLOYMENT.md](CLOUD_DEPLOYMENT.md).
- **Reason:** This gives the current controlled workflow a public demo URL without a purchased VPS or domain while keeping the runner private and the worker bounded to one run.
- **Consequence:** Three provider accounts, Google billing, secret management, and a manual worker invocation are required. The login is not multi-user authentication. A hosted smoke test must pass before claiming deployment.

## ADR-016: Zero-upfront single-owner hosting

- **Status:** Accepted as the current deployment plan; live operation is unverified.
- **Decision:** Host the existing Vercel API and dashboards against Neon Free. Run migrations, trusted seeding, and one queued worker run through a manually dispatched GitHub Actions workflow on a standard Ubuntu runner with the pinned Docker verification image. See [ZERO_UPFRONT_DEPLOYMENT.md](ZERO_UPFRONT_DEPLOYMENT.md).
- **Reason:** The owner's Google Cloud account requires an activation prepayment. The current controlled demo can use existing free-plan accounts and included GitHub Actions compute without an always-on server.
- **Consequence:** A run needs a manual workflow dispatch, a public allowlisted fixture repository, and private database settings in both Vercel and GitHub. The earlier Cloud Run plan in ADR-015 remains an option, but is not selected now. A hosted smoke test must pass before claiming deployment.

## Deferred decisions

- Live model provider and model identifier.
- Hosted queue/worker technology and retry/recovery semantics.
- Hosting and authorization for a future multi-user service.
- Hosted user authentication and provider authorization for private repositories (GitHub App or OAuth).
- Artifact storage provider and retention period.
- Public user authentication provider and authorization model.

Resolve each deferred choice in the milestone where its implementation is required, and add an accepted decision here.
