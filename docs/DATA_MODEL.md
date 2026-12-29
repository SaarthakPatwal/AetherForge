# Data Model

PostgreSQL is the record of every run. All tables below exist in `apps/api/src/aetherforge_api/models/` and in the Alembic migrations.

## Design principles

- PostgreSQL is the source of truth for durable workflow state.
- Use UUID primary keys for externally addressable records.
- Use foreign keys and constraints to preserve relationships.
- Store timestamps in UTC.
- Use JSONB for versioned structured payloads where fields legitimately vary; keep query-critical fields relational.
- Store large logs and artifacts outside ordinary rows when practical; persist their reference, size, and content hash.
- Avoid storing repository credentials. Store a provider reference or secret-manager key, never a plaintext token.
- Keep Pydantic API contracts separate from SQLAlchemy persistence models.

## Tables

| Entity | Important fields | Relationships / purpose |
|---|---|---|
| `users` | `id`, `provider_subject`, `password_hash`, `failed_logins`, `locked_until`, `created_at`, `status` | Owner of repositories and runs. The password columns are used only in accounts mode. |
| `repositories` | `id`, `owner_id`, `display_name`, `source_type` (`github` or `bundled`), `provider_repo_id`, `default_ref`, `status`, timestamps | Repositories an administrator approved. |
| `agent_cards` | `id`, `version`, `name`, `description`, `capabilities`, `input_schema`, `output_schema`, `allowed_tools`, `authorization_scopes`, `execution_mode`, `availability`, `active`, `owner_id`, `instructions` | The agent registry. Built-in cards are derived from executable classes. `owner_id` and `instructions` are set only for an agent that a person created. |
| `embeddings` | `model`, `content_hash`, `vector`, `created_at` | Cached vectors for search by meaning. The text is not stored. |
| `runs` | `id`, `workflow` (`repair` or `risk`), `objective_id`, `owner_id`, `repository_id` (repair only), `parent_run_id`, `objective`, `options`, `report`, `status`, limits, `base_revision`, `worker_deadline_at`, `worker_token`, `worker_seen_at`, `checkpoint`, timestamps | One objective and its temporary swarm. `report` holds the final result; the worker fields and `checkpoint` let another worker continue the run; `parent_run_id` links a follow-up. |
| `tasks` | `id`, `run_id`, `objective_id`, `title`, `description`, `required_capabilities`, `status`, `attempt_count`, `optional`, timestamps | Bounded delegated work. The composite run/objective foreign key prevents associating a task with the wrong objective. |
| `task_assignments` | `id`, `run_id`, `task_id`, `agent_id`, `agent_version`, `selection_reason`, `status`, timestamps | Who did a task, and why that agent was chosen. A replaced agent keeps its failed row. |
| `task_dependencies` | `run_id`, `task_id`, `depends_on_task_id` | Order of work inside one run. Cycles are rejected. |
| `run_events` | `id`, `run_id`, `sequence`, `event_type`, `summary`, `occurred_at` | Append-oriented event history; sequence is positive and unique within a run. Event summaries are concise; arbitrary tool output is not stored here. |
| `evidence` | `id`, `run_id`, `task_id`, `citation_id`, `kind`, `source_ref`, `summary`, `content_hash`, `details`, `created_at` | Citable facts. `citation_id` is the short ID that findings use. Source files are not stored. |
| `test_executions` | `id`, `run_id`, `phase`, `command_profile`, `exit_code`, `duration_ms`, `output`, `image_digest`, `created_at` | Sandbox results before and after each attempt. |
| `patch_proposals` | `id`, `run_id`, `task_id`, `base_revision`, `summary`, `diff`, `diff_hash`, `status`, `created_at` | Every proposed diff. Never applied. |
| `findings` | `id`, `run_id`, `task_id`, agent name and version, `execution_mode`, `kind`, `summary`, `citations`, `confidence`, `data`, `created_at` | Typed results that agents passed to each other. |
| `agent_calls` | `id`, `run_id`, `task_id`, `agent_name`, `kind`, `name`, `succeeded`, `duration_ms`, tokens, `detail`, `created_at` | Every tool and model call, without prompts. |
| `automated_reviews` | `id`, `run_id`, `proposal_id`, `reviewer_model`, `verdict`, `summary`, `created_at` | Advisory agent review of a patch. |
| `review_decisions` | `id`, `run_id`, `reviewer_id`, `decision`, `comment`, `created_at` | One final human decision per run. |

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
    RUNS ||--o{ FINDINGS : exchanges
    RUNS ||--o{ AGENT_CALLS : audits
    RUNS ||--o| RUNS : "is followed up by"
    RUNS ||--o{ TEST_EXECUTIONS : verifies
    RUNS ||--o{ PATCH_PROPOSALS : proposes
    RUNS ||--o| REVIEW_DECISIONS : receives
    TASKS ||--o{ EVIDENCE : supports
```

## Rules the database enforces

- A run's repository must belong to the run's owner, and only repair runs have one.
- A task, dependency, piece of evidence, or patch cannot point into another run.
- An assignment names an exact agent version that exists.
- Event sequence numbers are unique within a run, and a run has at most one human decision.
- Statuses, kinds, hashes, and sizes are checked by constraints as well as by the API.

There is no automatic deletion. Decide on retention before storing anything you do not control.
