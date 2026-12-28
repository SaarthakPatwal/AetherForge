# API

Every route except health starts with `/api/v1`. The interactive reference is at `/docs` while the API is running. Routes act for the current owner; another owner's records return 404. In the default mode that is the one configured owner. With `AETHERFORGE_AUTH_MODE=accounts`, data routes need a session cookie (401 without one), from `POST /auth/signup`, `POST /auth/login`, `POST /auth/logout`, and `GET /auth/me`, and run creation returns 429 past the daily limit.

## Runs

| Route | Purpose |
| --- | --- |
| `POST /runs` | Start a repair: `repository_id`, `objective`, `limits`, optional `case_id` |
| `POST /runs/risk` | Start a fictional risk investigation: `case_id`, `limits`, optional `simulate_failure` |
| `GET /runs` | Recent runs, with `limit` and `offset` |
| `GET /runs/{id}` | Status, limits, and final report |
| `POST /runs/{id}/cancel` | Stop a run |
| `POST /runs/{id}/review` | Record one decision: `approve`, `reject`, or `investigate`, with a comment |
| `GET /runs/{id}/review` | Read the decision |
| `POST /runs/{id}/follow-up` | Start a new swarm after an `investigate` decision; allowed once |

Limits are `max_duration_seconds`, `max_retries`, and `max_tool_calls`. A request never includes evidence, source code, commands, or URLs.

## What a run recorded

| Route | Returns |
| --- | --- |
| `GET /runs/{id}/tasks` | Tasks, dependencies, assignments, and why each agent was selected |
| `GET /runs/{id}/findings` | Typed findings that agents exchanged |
| `GET /runs/{id}/evidence` | Citable references |
| `GET /runs/{id}/calls` | Model and tool calls with outcome, time, and tokens |
| `GET /runs/{id}/patch-proposals` | Every proposed diff |
| `GET /runs/{id}/tests` | Sandbox results |
| `GET /runs/{id}/automated-reviews` | The reviewer agent's opinion |
| `GET /runs/{id}/events` | Audit trail, paged with `after_sequence` |
| `GET /runs/{id}/stream` | The same events live (Server-Sent Events) |

## Setup information

| Route | Returns |
| --- | --- |
| `GET /agents`, `GET /agents/{id}` | Active agent cards; filter with `capability` |
| `GET /repositories`, `GET /repositories/{id}` | Enrolled repositories |
| `GET /repair-cases`, `GET /risk-cases` | Approved cases, without their answers |
| `GET /runtime` | Whether a model, source sharing, and the router are configured |
| `GET /health`, `GET /health/ready` | Process and database checks |

## Run states

`queued` → `planning` → `running` → `awaiting_review` → `completed`, `rejected`, or `needs_investigation`.

A run can also end in `needs_investigation` when the swarm cannot finish, `failed` when time runs out, or `cancelled`. Errors have a stable `code` and a safe message.
