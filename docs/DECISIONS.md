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

- **Status:** Replaced by ADR-018.
- **Decision:** Planning depends on the provider-independent `PlannerModel` protocol. Use a deterministic fake for the local planning checkpoint; add a real provider only after a baseline and cost/security requirements are defined.
- **Reason:** Supports testing and limits provider coupling.
- **Consequence:** Store provider/model identifiers and prompt versions with run records; do not claim fine-tuning in the MVP.

## ADR-006: Four initial executable agent roles

- **Status:** Replaced by ADR-017. The original four fixed roles are now 23 registered agents.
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

- **Status:** Closed. The local product goes beyond this scope; hosting is still open.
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
- **Consequence:** A run whose deadline has passed is failed by the next worker poll. Interrupted runs were not resumed until ADR-024.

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

- **Status:** Withdrawn. The Google Cloud Run path was never deployed and its code was removed.
- **Decision:** Host the existing FastAPI application and bundled dashboards on Vercel, PostgreSQL on Neon, a one-run worker as a Cloud Run Job, and the fixed pagination runner as a private Cloud Run service. Gate the web entrypoint with one shared demo login. Run the setup job and worker job explicitly.
- **Reason:** This gives the current controlled workflow a public demo URL without a purchased VPS or domain while keeping the runner private and the worker bounded to one run.
- **Consequence:** Three provider accounts, Google billing, secret management, and a manual worker invocation are required. The login is not multi-user authentication. A hosted smoke test must pass before claiming deployment.

## ADR-016: Zero-upfront single-owner hosting

- **Status:** Accepted as the current deployment plan; live operation is unverified.
- **Decision:** Host the existing Vercel API and dashboards against Neon Free. Run migrations, trusted seeding, and one queued worker run through a manually dispatched GitHub Actions workflow on a standard Ubuntu runner with the pinned Docker verification image. See [ZERO_UPFRONT_DEPLOYMENT.md](ZERO_UPFRONT_DEPLOYMENT.md).
- **Reason:** The owner's Google Cloud account requires an activation prepayment. The current controlled demo can use existing free-plan accounts and included GitHub Actions compute without an always-on server.
- **Consequence:** A run needs a manual workflow dispatch, a public allowlisted fixture repository, and private database settings in both Vercel and GitHub. A hosted smoke test must pass before claiming deployment.

## ADR-017: One swarm engine for every workflow

- **Status:** Accepted
- **Decision:** Repair and risk share one engine in the core package. It owns agent selection, replacement, recruitment, limits, evidence checks, and escalation. A journal interface writes to PostgreSQL in the application and to memory in tests and the showcase.
- **Reason:** The earlier repair script and risk function duplicated ideas but shared no code, and the repair agents were database rows that nothing executed.
- **Consequence:** A new workflow needs agents, a plan, and a report. LangGraph, Redis, Celery, and a vector database were considered and not added, because no current requirement needs them.

## ADR-018: One model gateway, with source kept local by default

- **Status:** Accepted
- **Decision:** Ollama, OpenAI, and OpenRouter use one chat-completions client with strict schemas. Repository source goes to a hosted provider only after an explicit setting.
- **Reason:** One path is easier to test and to secure than one adapter per provider.
- **Consequence:** A provider must support structured output. Every model agent has a rule-based or tool-based fallback.

## ADR-019: Execute patches only for approved cases

- **Status:** Accepted
- **Decision:** An objective must match a case in `repair_cases.json` before any patch is written or run. Held-out checks belong to the case.
- **Reason:** Verification needs a trusted test, and running arbitrary repositories needs stronger isolation than a container.
- **Consequence:** Adding a case is an administrator's code change. The hosted runner is narrower still: it runs only recorded fixes identified by hash.

## ADR-020: Use the LoRA adapter only to propose specialists

- **Status:** Accepted
- **Decision:** The adapter classifies which specialists a signal needs. It runs as a separate local process and is optional. The coordinator validates its proposal and falls back to keyword rules.
- **Reason:** The first adapter received the scenario label in its input, so it learned a lookup. Choosing a team from plain text is a real decision that can be measured against a baseline.
- **Consequence:** Training libraries stay out of the application environment.

## Deferred decisions

- Password reset and account administration.
- Isolation strong enough for unapproved repositories.
- Hosted model provider, artifact storage, and data retention.

## ADR-021: Optional local accounts

- **Status:** Accepted
- **Decision:** Keep single-owner mode as the default. Accounts mode adds invite-code sign-up, scrypt password hashes, and signed cookie sessions using only the standard library.
- **Reason:** A shared hosted demo needs private histories and protection of a free model quota, without an external identity service.
- **Consequence:** No password reset or server-side session list.

## ADR-022: Allow the operator's own local projects

- **Status:** Accepted
- **Decision:** The operator may register one file and a failing test from a local project. The sandbox runs a filtered copy; nothing is written to the project.
- **Reason:** It makes repair useful beyond the bundled cases without accepting strangers' code.
- **Consequence:** Refines ADR-019: a case is now either bundled code or an explicit local registration. The hosted deployment still runs bundled cases only.

## ADR-023: Run independent agents on threads

- **Status:** Accepted
- **Decision:** Ready tasks run together in one worker process; selection and acceptance stay sequential in plan order.
- **Reason:** Hosted model calls spend their time waiting. Separate agent services would add operation without adding capability.

## ADR-024: Resume interrupted runs from the audit records

- **Status:** Accepted
- **Decision:** A worker shows signs of life and holds a token. Another worker takes over a silent run, rebuilds the engine's state from the stored tasks, findings, and evidence plus a small checkpoint, and continues.
- **Reason:** The records needed to continue already existed for the audit trail. Losing ten minutes of model work to a closed laptop was the largest weakness of the local setup.
- **Consequence:** Refines ADR-011. An interrupted call is repeated. The token, not the clock, decides who may write.

## ADR-025: Search by meaning with a local model and no vector database

- **Status:** Accepted, off by default because it needs a download
- **Decision:** Merge the word search with embeddings from a local Ollama model. Cache vectors by content hash in PostgreSQL. Only an address on this computer is accepted.
- **Reason:** A question often uses other words than the code. On 24 plain questions a right file was among the first three 13 times instead of 6 ([measurement](EVALUATION.md#does-search-by-meaning-help)). Keeping it local avoids sending a whole repository to a provider.
- **Consequence:** It needs one more model download. A vector database or extension becomes worthwhile only when searching across many repositories.

## ADR-026: Let people add agents as instructions, not code

- **Status:** Accepted
- **Decision:** A person's agent is a name, a description, instructions, and permission to read code. It is private to its owner, optional in the plan, and limited to repository questions.
- **Reason:** It opens the registry to users without running code from them.
- **Consequence:** An own agent can influence the answer through its report, as any teammate can. It cannot recruit, approve, or reach other tools.

## ADR-027: What a model remembers is not evidence

- **Status:** Accepted
- **Decision:** If an answer names a file that no agent opened, the team opens it and answers again. If a named file is still unread at the end, confidence is low. The challenger sees what the investigator said about the code.
- **Reason:** On a well-known project a hosted model gave a correct explanation from its training, with the wrong file and high confidence. Asking it not to was not enough.
- **Consequence:** Such a question costs a few more calls. An answer from memory that names a file the team did read is still possible.

## ADR-028: Host on Azure Container Apps

- **Status:** Accepted, live since 2026-12-30
- **Decision:** Run one container image as a website that scales to zero and as a worker job that a submission starts. Neon stays the database. The website starts the job with its managed identity, and GitHub Actions deploys through short-lived OIDC sign-in.
- **Reason:** The student plan needs no card, and it runs the same container that is tested locally. No Azure password is stored anywhere.
- **Consequence:** Replaces Vercel in ADR-016 as the first choice; Vercel remains the fallback. Repair is off online because a container app offers no Docker. Azure's role for starting jobs also allows reading that job's secrets, which the website already has.
