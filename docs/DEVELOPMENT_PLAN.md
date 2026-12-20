# Development Plan

**Target:** one month for a deployable, bounded MVP. This is a schedule target, not a promise or a measured estimate. AI can draft and implement code quickly, but integration, verification, security checks, and deployment remain required work.

## MVP definition

Demonstrate one authorized Python repository repair from objective submission through capability selection, patch proposal, isolated tests, independent review, human decision, and audit history in a deployed application.

## Week 1 — Foundation and data/API vertical slice

- Confirm design documents and deployment boundary.
- Define core Pydantic/domain contracts.
- Add SQLAlchemy persistence models and the first Alembic migration.
- Create the API skeleton, health endpoint, repository registration boundary, and run record endpoints.
- Start PostgreSQL locally and verify create/read behavior.

**Gate:** a user can submit a valid run record and retrieve it; invalid input is rejected; migrations work from a clean database.

## Week 2 — Registry, model gateway, and workflow

- Add versioned agent cards and structured capability filtering.
- Add the provider-independent model interface and deterministic fake.
- Implement planner and task/run state transitions.
- Add worker handoff for runs that outlive an HTTP request.

**Gate: achieved locally.** The API accepts a run, the PostgreSQL polling worker claims it, a deterministic provider-independent fake returns a validated plan, and the registry selects seeded agents by capability. The worker then performs bounded, read-only inspection of the allowlisted public GitHub repository and stores evidence references at a pinned revision. The API accepts a bounded diff for an assigned repair task at that exact revision, stores it for human inspection, and waits for one owner review decision. Tests verify planning, evidence, proposal validation, review transitions, owner scoping, and safe failures. No repository code is executed or changed.

## Week 3 — Repository tools, sandbox, and review

- Implement controlled patch generation and application on an isolated working copy.
- Produce a patch proposal and baseline/patched test evidence.
- Run repository tests in the separately restricted runner.
- Add independent reviewer findings, cancellation, limits, and human review decisions.

**Gate:** one controlled task completes through patch, test, review, and human decision; security boundary checks pass for the demo scope.

## Week 4 — Dashboard, deployment, and evaluation

- Build task submission, live status, diff/evidence, and review screens.
- Connect the interface to the API and SSE events.
- Deploy web, API, worker, database, and restricted runner using the chosen hosting setup.
- Run end-to-end acceptance checks, document limitations, and capture measured results.

**Gate:** a clean deployment can complete the controlled demo task, display evidence, record a human decision, and preserve its audit history.

## Scope cuts if schedule slips

Preserve the full verified workflow with a controlled repository set. Defer marketplace browsing UI, learned ranking, semantic discovery, multi-language support, fine-tuning, synthetic enterprise-risk demonstration, complex analytics, and unrestricted user-supplied repositories before cutting testing, evidence, human review, or isolation.

## Working method

- Work one milestone at a time and keep changes reviewable.
- AI may draft or implement code; inspect generated changes and run the acceptance checks.
- Do not mark a gate passed until its evidence is available.
- Record actual completion dates, test results, blockers, and scope changes in [PROGRESS.md](PROGRESS.md).
- Commit only after reviewing the diff and confirming no secrets or unintended files are included.
