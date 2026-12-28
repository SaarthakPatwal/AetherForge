# AetherForge Development Progress

**Last updated:** 2026-12-28

## Current deployment direction — 28 December 2026

The selected single-owner controlled-demo plan is [Vercel + Cloud Run + Neon](CLOUD_DEPLOYMENT.md). Added a Vercel entrypoint with a shared demo login and optional Google identity-token authentication for the private fixed runner. The earlier VPS and Render sections below record completed local experiments, not the current hosting choice. Cloud deployment, live provider calls, and hosted end-to-end checks remain unverified.

## Follow-up — 23 December 2026

**VPS deployment checkpoint:** Docker Compose on one VPS and OpenAI are the selected targets. Added a nonroot application image, an internal PostgreSQL network, separate API and worker networks, mounted secret files, a migration job, and loopback-only dashboard access. An isolated local Compose smoke test built and started the stack, applied the current migration, and verified API readiness and dashboard HTTP 200. General repository sandboxing, authentication/TLS, a live model call, and actual VPS deployment remain open. See [VPS deployment](VPS_DEPLOYMENT.md).

**Verification after this checkpoint:** 205 tests passed with Chromium and Docker enabled. Ruff lint and formatting passed; Pyright reported zero errors, warnings, or information messages. The smoke stack was removed after verification.

**Hosted runner checkpoint:** Added a separate, restricted runner for the fixed pagination fixture. The worker reached it across an internal network and verified baseline exit 1 followed by patched exit 0. The runner had no database or OpenAI secret. The full suite now passes **206 tests**. This is not a general untrusted-code runner or a complete production deployment.

**Current checkpoint:** Live run event delivery now uses owner-scoped, resumable Server-Sent Events. The dashboard listens for events and refreshes the selected run; periodic refresh remains available when a connection drops. The SSE frame and cursor boundary tests pass. Full browser and Docker suite: **202 passed**. See [the event stream log](EVENT_STREAM_LOG_2026-12-23.md).

Chromium desktop/mobile dashboard tests now pass, including review/cancel, empty-state and error handling. Fixed cross-run review comment carryover and disabled actions while loading/mutating. A live local API empty-state screenshot was inspected. Added an opt-in OpenAI planner using validated Responses Structured Outputs; the worker selects it through configuration. Live provider validation remains blocked by the absence of an API key. Full suite with browser and Docker cases: **194 passed**. See [the combined log](COMBINED_WORK_LOG_2026-12-23.md) and [provider setup](MODEL_INTEGRATION.md).

## Current status

- Current phase: Agent-swarm workflow foundation
- Current milestone: Persist and retrieve controlled baseline/patched test evidence
- Git branch: `main`
- Previous implementation commit: `dc3ea0a` (`feat: generate and verify a controlled pagination repair in the worker`)
- Local PostgreSQL: PostgreSQL 18.7 through Docker Compose, exposed on host port `5433`
- Applied migration: `c8e14b9a37fd` (`Add test execution results`)

## Completed

- Initialized the Git repository, Python project, dependency lockfile, and development tools; documented architecture, security, API, evaluation, deployment, and milestone plans.
- Added framework-independent domain contracts for objectives, agent cards, tasks, dependencies, assignments, tool requests/results, run limits/events/state, and model versions.
- Added API settings, SQLAlchemy persistence models, Alembic migrations, local PostgreSQL, agent registry, allowlisted repository seeding, and health/repository/run/task endpoints.
- Added transaction-neutral persistence for runs, ordered run events, tasks, task dependencies, and version-pinned agent assignments.
- Added owner-scoped task inspection and a PostgreSQL polling worker that claims queued runs with `FOR UPDATE SKIP LOCKED`.
- Added a provider-independent `PlannerModel` protocol, validated `TaskPlan` contract, deterministic fake planner, idempotent demo-agent seeding, and stable capability matching.
- The worker persists planned tasks, dependency edges, and agent assignments as one transaction, then moves the run to `executing`. Unsupported capabilities and planner failures move the run to `needs_investigation` with safe event summaries.
- The worker now marks the inspection task running, reads a bounded snapshot from the allowlisted public GitHub repository, pins the run to the resolved commit SHA, and stores references, summaries, SHA-256 hashes, and limited metadata. It does not persist file contents or execute repository code.
- Added an owner-scoped `GET /api/v1/runs/{run_id}/evidence` endpoint and an `evidence` table with task/run integrity, validation checks, and a run/time index.
- Added owner-scoped patch proposal create/list endpoints. A proposal must match the run's pinned revision and an assigned repair task; API validation limits it to text changes in up to 20 safe existing files and 100,000 characters. PostgreSQL stores the proposal and a SHA-256 diff hash. No patch is applied or executed.
- Recording a proposal completes the assigned repair task and moves the run to `awaiting_review`. Added one-time approve/reject/investigate review recording and retrieval, with the decision, reviewer, comment, run transition, and ordered audit event stored transactionally.
- Added a local CLI worker: `uv run python -m aetherforge_api.worker`; `--once` processes at most one queued run. Seed local agents with `uv run python -m aetherforge_api.seed_agents`.
- Added PostgreSQL-backed tests covering API submission through worker planning, deterministic output, capability assignment, dependencies, failure handling, and domain plan validation.

## Current verification

- Ruff lint and format checks pass.
- Pyright reports zero errors, warnings, or information messages.
- Suite with the Docker acceptance case enabled: 182 passed.
- Alembic reports revision `b7e3c1d9a542 (head)` with no schema drift.
- The local `.env` remains ignored and was not included in repository changes.

## Checkpoint boundary

The local planning, inspection, proposal, and human-decision gate is complete after final verification: an API-submitted objective can become a recorded plan, capability-matched assignments, commit-pinned evidence, a bounded unapplied diff, and one owner decision. The planner is a deterministic fake and does not call a real model. The system does not apply patches or execute repository code. Sandboxed tests, independent automated review, and durable worker lease/recovery remain future work.

## Remaining milestones

- Coding/repair worker, isolated test runner, and test evidence.
- Independent reviewer, durable worker recovery, and remaining resource limits.
- SSE progress, dashboard, deployment, end-to-end evaluation, and security acceptance checks.
- Model fine-tuning remains a later research phase after collecting a measured baseline.

## Next

- Select and verify the isolated sandbox boundary before adding patch application or repository test execution.
- Keep repository enrollment allowlisted until authentication, provider authorization, and sandbox controls are verified.


## Cancellation checkpoint

- Added owner-scoped POST /api/v1/runs/{run_id}/cancel.
- Cancellation locks the run and atomically cancels unfinished tasks and assignments, records completion timestamps, and appends one audit event.
- Repeated cancellation is idempotent. Completed, failed, and investigation runs return a conflict; unknown or other-owner runs stay hidden.
- Completed tasks and evidence remain available. Existing state checks prevent cancelled runs from accepting worker results, proposals, or review decisions.
- Cancellation does not interrupt an HTTP read already in progress; its result cannot complete a cancelled run. Forced process interruption and worker leases remain future work.
- Verification: 175 tests passed; Ruff lint/format and Pyright clean.


## Worker deadline checkpoint

The worker starts a monotonic duration budget when it claims a run. It checks this budget after planning, before inspection, and after inspection (including provider failure paths). Late results are discarded. Active runs become failed with one run.timed_out event; unfinished tasks and assignments are cancelled atomically. Existing cancellation and final review states are preserved.

This is cooperative enforcement for one worker invocation, excluding queue wait and human review time. It cannot forcibly interrupt a blocked provider call. Durable leases, restart recovery, retry budgets, and tool-call accounting remain future work. No sandbox execution was added.

Verification: 178 tests passed, Ruff and Pyright clean. No new dependency or migration was required.


## Incremental event history checkpoint

Added bounded cursor reads to the event-history API. Clients fetch up to 100 ordered records and resume after the last sequence without retrieving older events again. Ownership is enforced on every page. Tests cover pagination, newly appended events, invalid limits, missing/other-owner runs, and HTTP behavior. Verification: 181 tests passed; Ruff and Pyright clean. Live SSE remains planned.

## Controlled repair verification

The local evaluation now reproduces a parser regression and verifies the stored fixture proposal in disposable Docker containers. See [the daily log](REPAIR_VERIFICATION_LOG.md) for results, scope, and replay instructions. General worker integration and independent model review remain open.

## Generated repair checkpoint

The worker now generates and verifies a second controlled repair before human review. See [the combined daily log](COMBINED_REPAIR_LOG_2026-12-22.md) for both cases, acceptance results, limitations and replay commands. Suite with both Docker cases enabled: 183 passed.

## Test evidence checkpoint — 22 December 2026

- Added migration `c8e14b9a37fd` and the `test_executions` SQLAlchemy model with database checks for supported phases, nonnegative duration, bounded output, and a nonblank command profile.
- The verifier reports duration for each sandbox run. After verification, the worker writes both records with the patch proposal and audit event in its database transaction.
- `GET /api/v1/runs/{run_id}/tests` returns evidence only for the controlled owner. Test commands remain server-selected; API clients cannot submit arbitrary commands.
- Verification: Ruff passed; Pyright reported 0 errors, warnings, or information messages; 183 tests passed with the opt-in Docker case enabled; `uv run alembic check` reported no new upgrade operations.

## Completion estimate

### Advisory repair review checkpoint

The controlled pagination repair now receives a separate assessment before its proposal and test evidence are committed. The assessment is stored with the proposal, appears in the run event history, and is visible through an owner-scoped API and the dashboard. The local default uses a fixed policy reviewer; a separate OpenAI reviewer adapter is available in settings but is not enabled in the VPS stack. Human approval still decides the run outcome and does not apply or merge the patch. Migration `e924f58a79ac` is applied locally. Ruff, Pyright, Alembic schema check, and all 206 tests passed with browser and Docker cases enabled.

General model-generated patching, robust worker recovery, live OpenAI evaluation, public authentication, and fine-tuning remain open. The project is not complete.

### Worker restart recovery checkpoint

The worker now stores an absolute deadline when it claims a run. On each polling pass it finds one overdue `planning` or `executing` run, marks it failed, cancels unfinished tasks and assignments, and appends the existing timeout event. This prevents newly claimed runs from staying stuck after a worker restart. Migration `d724f0b936ae` adds the indexed deadline column. A recovery pass does not replay a run because a stopped worker may already have performed an external action. Runs claimed before this migration have no deadline and require manual investigation. This does not provide a worker lease or heartbeat, and an active operation is still cooperatively bounded.

Verification: Ruff and Pyright clean, Alembic found no schema drift, 209 tests passed with browser and Docker cases enabled. A live VPS recovery drill remains to be done.

### Controlled evaluation baseline

Added a repeatable aggregation command and saved report for the two bundled repair fixtures. Both failed before their known repair and passed afterward in the restricted Docker runner. This measures the test infrastructure, not OpenAI planning, autonomous repair, or fine-tuning. See [EVALUATION.md](EVALUATION.md) and [the report](../evaluation/baseline_report.json).

### Continuous integration checkpoint

Added `.github/workflows/ci.yml` for pushes and pull requests to `main`. It installs Python and locked dependencies, starts an ephemeral PostgreSQL 18.7 service, applies migrations, runs Ruff and Pyright, installs Chromium, runs the full browser/Docker/Python suite, and replays the controlled evaluation baseline. It uses no OpenAI key or production database credentials. The workflow must run on GitHub before its remote result can be claimed; local checks alone do not verify the hosted runner.

### Automated review integrity checkpoint

The review store now checks that a proposal belongs to the run and owner before saving a finding. Migration `c73c62db478a` adds a composite foreign key so PostgreSQL also rejects cross-run review links. Tests cover a mismatched run and a fixed reviewer that flags contradictory evidence or an unexpected formula. The full local suite passed 213 tests with Docker and browser checks enabled; Ruff, Pyright, and Alembic schema checks were clean.

### Task dependency ordering checkpoint

Added a shared check that all prerequisite tasks are completed before starting repository inspection or accepting a repair proposal. The controlled automated reviewer now completes its assigned review task and assignment when its finding is stored. Tests cover blocked inspection, blocked patch submission, and review task completion. Ruff, Pyright, Alembic schema check, and the full Docker/browser suite passed (214 tests). This enforces ordering for the implemented paths; a general agent scheduler and arbitrary repository execution are still open work.

### Synthetic risk swarm prototype

Added a versioned, fictional incident and policy dataset, a capability-discovered local four-agent swarm for each, typed result exchange, approved-evidence citation checks, contradiction and gap reporting, a human-review boundary, and explicit swarm dissolution on a recorded decision. Missing agents, missing essential evidence, unauthorized citations, and agent failures stop the investigation. The CLI saves `evaluation/risk_demo_report.json`; it makes no model calls and is not integrated into the API or dashboard. Ruff, Pyright, Alembic schema checks, and the Docker/browser-enabled suite passed (219 tests). See [RISK_DEMO.md](RISK_DEMO.md). Fine-tuning and a generalized adaptive swarm are still open.

### Synthetic risk API checkpoint

Extracted a shared strict case loader and exposed the two bundled risk cases through read-only API routes. The API and CLI use the same source data and investigation code. Tests verify distinct teams, excluded unapproved evidence, unknown-case responses, and duplicate-case rejection. Ruff, Pyright, the full Docker/browser suite (222 tests), the API image build, and a packaged-case smoke test passed locally. No risk run or human decision is persisted; these routes do not replace the authenticated repair workflow.

### Synthetic adapter data checkpoint

Generated 48 project-authored fictional routing examples with whole case families separated into train (32), validation (8), and held-out test (8). The manifest records split hashes. Tests reject family leakage, duplicate IDs, invalid status or team labels, and citations to unapproved evidence. A scorer checks base or adapter predictions for JSON validity, team selection, exact and authorized citations, and status on the same held-out split. A pinned Qwen2.5-0.5B-Instruct model was used for a small local LoRA experiment on the RTX 4060. The selected 80-step adapter scored 7/8 fully correct on validation and 8/8 on the held-out synthetic test; the base model had 0/8 schema-valid test outputs under the same greedy generation budget. The adapter weights, provenance, predictions, and reports are versioned under `training/`. This measures a narrow templated routing task, not general risk reasoning or repository repair. The validation failure cited unapproved evidence, so code-level authorization must remain mandatory. See [training/README.md](../training/README.md).

### Synthetic risk browser checkpoint

Added `/risk-demo/`, a read-only page that loads the versioned synthetic investigations from the API and shows temporary agent recruitment, cited findings, contradictions, gaps, and audit events. It links from the local repair dashboard. Desktop and mobile Chromium checks passed against actual risk API responses. Ruff, Pyright, the full suite (230 tests), the API image build, and an in-image asset/case smoke test passed. It does not persist human decisions or turn these reports into general worker runs.

### Single-user public edge preparation

Added an optional Caddy/Compose profile that removes the API host port, authenticates every public request over HTTPS, and strips Basic credentials before proxying. The edge is configured through a private auth snippet and a domain name; no credentials are committed. A disposable local TLS smoke test passed anonymous/wrong 401, correct 200, and upstream credential stripping. Compose configuration validation passed. No VPS, public domain certificate, live OpenAI request, backup/recovery drill, or app-native multi-user authentication has been verified.

### Bounded risk-agent failover

The synthetic risk registry now offers ordered backup specialists. If an agent raises during execution, the swarm tries one backup for that capability, records the substitution, and continues only if the backup produces an authorized finding. Invalid capabilities or unauthorized citations stop the run immediately; a failed backup also stops for investigation. Tests cover recovery, exhausted failover, and the hard evidence boundary. This local demonstration still does not provide general worker scheduling, persistent risk runs, or arbitrary agent execution.

### Public portfolio demo preparation

Added a separate read-only FastAPI entry point, a Docker image that copies only the fictional risk modules and assets, and a free Render Blueprint. The image has no database or model secret configuration and exposes no repair routes. The built image passed local HTTP checks for both cases, a report, the browser page, and a blocked repair route. No public URL has been verified yet. The published showcase must be described as a synthetic risk demo, not a hosted repair service or live adapter inference.

### Local dashboard — 23 December 2026

Added `/dashboard/` for repository selection, objective submission, recent runs, task/event/evidence/patch/test inspection, cancellation, and human review. It uses the existing controlled demo identity and polls every five seconds. This dependency-free local UI precedes the planned production frontend. HTTP asset checks and the complete Docker-enabled suite passed (184 tests); browser interaction/visual verification remains open. See [the dashboard work log](DASHBOARD_WORK_LOG.md).

Planning estimate, not a measured metric: about 60% of the backend repair-workflow MVP is implemented. The broader project vision is less complete because the dashboard, real model integrations, independent review, generalized sandboxed patching, deployment, and fine-tuning/evaluation remain. A single overall percentage would hide those substantial remaining areas.
