# Data Model

**Status:** `agent_cards`, `users`, `repositories`, `runs`, `run_events`, `tasks`, `task_assignments`, `task_dependencies`, read-only inspection `evidence`, bounded `patch_proposals`, and `review_decisions` have SQLAlchemy models and applied migrations. Test-execution persistence remains planned.

## Design principles

- PostgreSQL is the source of truth for durable workflow state.
- Use UUID primary keys for externally addressable records.
- Use foreign keys and constraints to preserve relationships.
- Store timestamps in UTC.
- Use JSONB for versioned structured payloads where fields legitimately vary; keep query-critical fields relational.
- Store large logs and artifacts outside ordinary rows when practical; persist their reference, size, and content hash.
- Avoid storing repository credentials. Store a provider reference or secret-manager key, never a plaintext token.
- Keep Pydantic API contracts separate from SQLAlchemy persistence models.

## Proposed entities

| Entity | Important fields | Relationships / purpose |
|---|---|---|
| `users` | `id`, `provider_subject`, `created_at`, `status` | Owner of repositories and runs. Authentication provider choice is deferred. |
| `repositories` | `id`, `owner_id`, `display_name`, `source_type`, `provider_repo_id`, `default_ref`, `status`, timestamps | Registered authorized repository metadata. Do not expose arbitrary local paths in API responses. |
| `agent_cards` | `id`, `version`, `name`, `capabilities`, `input_schema`, `output_schema`, `allowed_tools`, `authorization_scopes`, `availability`, `active` | Versioned registry entries used during selection. |
| `runs` | `id`, `objective_id`, `owner_id`, `repository_id`, `objective`, `status`, `max_duration_seconds`, `max_retries`, `max_tool_calls`, `base_revision`, timestamps | Top-level repair execution with a durable objective ID, database-validated limits and lifecycle status. A composite foreign key ensures the repository belongs to the run owner. Transaction-neutral persistence operations create the initial queued event and leave commit or rollback to the caller. |
| `tasks` | `id`, `run_id`, `objective_id`, `title`, `description`, `required_capabilities`, `status`, `attempt_count`, timestamps | Bounded delegated work. The composite run/objective foreign key prevents associating a task with the wrong objective. |
| `task_assignments` | `id`, `run_id`, `task_id`, `agent_id`, `agent_version`, `status`, timestamps | Assignment history pinned to a specific registered agent-card version. |
| `task_dependencies` | `run_id`, `task_id`, `depends_on_task_id` | Same-run dependency edges; composite foreign keys reject cross-run edges and a check rejects self-dependencies. Multi-node cycle detection belongs in the planner. |
| `run_events` | `id`, `run_id`, `sequence`, `event_type`, `summary`, `occurred_at` | Append-oriented event history; sequence is positive and unique within a run. Event summaries are concise; arbitrary tool output is not stored here. |
| `evidence` | `id`, `run_id`, `task_id`, `kind`, `source_ref`, `summary`, `content_hash`, `details`, `created_at` | Implemented for repository inspection: file/line reference, concise summary, SHA-256 of inspected content, pinned revision and line metadata. Source contents are not persisted. Other evidence types remain planned. |
| `test_executions` | `id`, `run_id`, `phase`, `command_profile`, `exit_code`, `duration_ms`, `output`, `image_digest`, `created_at` | Implemented for the controlled pagination repair. Stores baseline and patched results, a bounded output tail, and the pinned sandbox image. Run ownership is checked by the read API; command profiles are server-defined. |
| `patch_proposals` | `id`, `run_id`, `task_id`, `base_revision`, `summary`, `diff`, `diff_hash`, `status`, `created_at` | Implemented for bounded proposals. Each diff is tied to an assigned repair task and the run's pinned revision; it is stored for human inspection and is never applied or executed. |
| `review_decisions` | `id`, `run_id`, `reviewer_id`, `decision`, `comment`, `created_at` | Implemented as one immutable owner decision per run. It records approve/reject/investigate and the final run state; it does not apply or publish a patch. |

## Relationship overview

```mermaid
erDiagram
    USERS ||--o{ REPOSITORIES : owns
    USERS ||--o{ RUNS : submits
    REPOSITORIES ||--o{ RUNS : targets
    RUNS ||--o{ TASKS : contains
    TASKS ||--o{ TASK_ASSIGNMENTS : assigned
    AGENT_CARDS ||--o{ TASK_ASSIGNMENTS : selected
    RUNS ||--o{ RUN_EVENTS : records
    RUNS ||--o{ EVIDENCE : collects
    RUNS ||--o{ TEST_EXECUTIONS : verifies
    RUNS ||--o{ PATCH_PROPOSALS : proposes
    RUNS ||--o{ REVIEW_DECISIONS : receives
    TASKS ||--o{ EVIDENCE : supports
```

## Index and integrity candidates

- Index `runs(owner_id, created_at)` and `runs(status, updated_at)` for history and worker selection.
- Unique `agent_cards(name, version)` and `(id, version)` (implemented).
- Unique `run_events(run_id, sequence)` (implemented).
- Composite assignment foreign keys pin each task to its run and an exact agent-card version (implemented).
- Composite dependency foreign keys constrain both task endpoints to the same run; self-edges are rejected (implemented).
- Composite foreign key from each run to `(repository_id, owner_id)` ensures the owner owns the repository (implemented).
- Run events reference `runs` with deletion restricted to preserve audit history (implemented).
- Evidence references a task and run together, validates its kind and SHA-256 format, and is indexed by run and creation time (implemented).
- Patch proposals reference a task and run together, validate revision length, diff size, status, and SHA-256 format, and are indexed by run and creation time (implemented).
- A unique run constraint limits human review to one decision; foreign keys link the decision to its run and reviewer (implemented).
- Add foreign keys from future run-owned records to `runs`; define retention before enabling account deletion.
- Add database constraints for valid enum-like states and review decisions where appropriate.
- Add indexes for repository ownership and agent capability lookup only after query patterns are known.

## Retention and artifacts

Define retention before hosted release. Artifact records should include a safe storage key, byte size, media type, and cryptographic content hash. Avoid logging full source files, environment variables, secrets, or unnecessary repository contents. The deployment provider and retention interval remain deferred decisions.

## SQLAlchemy learning goals

Implementation should make generated SQL observable in development. Learn and explain primary/foreign keys, indexes, `NOT NULL`, unique constraints, transactions, joins, and migration up/down behavior. Use SQLAlchemy Core or parameterized SQL for queries where explicit SQL improves clarity; never build SQL by concatenating user input.
