# API

Every route except health starts with `/api/v1`. The interactive reference is at `/docs` while the API is running. Routes act for the current owner; another owner's records return 404. In the default mode that is the one configured owner. With `AETHERFORGE_AUTH_MODE=accounts`, data routes need a session cookie (401 without one), from `POST /auth/signup`, `POST /auth/login`, `POST /auth/logout`, and `GET /auth/me`, and run creation returns 429 past the daily limit.

## Runs

| Route | Purpose |
| --- | --- |
| `POST /runs` | Start a repair: `repository_id`, `objective`, `limits`, optional `case_id` |
| `POST /runs/question` | Ask about a public repository: `repository_url`, `question`, `limits`, optional `agent_ids` (up to three of your own agents) |
| `POST /runs/risk` | Start a fictional risk investigation: `case_id`, `limits`, optional `simulate_failure` |
| `GET /runs` | Recent runs, with `limit` and `offset` |
| `GET /runs/{id}` | Status, limits, and final report |
| `POST /runs/{id}/cancel` | Stop a run |
| `POST /runs/{id}/review` | Record one decision: `approve`, `reject`, or `investigate`, with a comment |
| `GET /runs/{id}/review` | Read the decision |
| `POST /runs/{id}/follow-up` | Start a new swarm after an `investigate` decision; allowed once |

Limits are `max_duration_seconds`, `max_retries`, and `max_tool_calls`. A request never includes evidence, source code, or commands. The only URL accepted is the address of a public GitHub repository.

## Your own agents

| Route | Purpose |
| --- | --- |
| `GET /own-agents` | The agents you created |
| `POST /own-agents` | Create one: `name`, `description`, `instructions`, `may_search`; 409 if the name is taken or you have ten |
| `PUT /own-agents/{id}` | Replace it with a new version, which has a new ID |
| `DELETE /own-agents/{id}` | Take it out of use; finished runs keep their record |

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
| `GET /agents`, `GET /agents/{id}` | Active built-in agent cards and your own; filter with `capability` |
| `GET /repositories`, `GET /repositories/{id}` | Enrolled repositories |
| `GET /repair-cases`, `GET /risk-cases` | Approved cases, without their answers |
| `GET /runtime` | Whether a model, source sharing, search by meaning, and the router are configured |
| `GET /health`, `GET /health/ready` | Process and database checks |

## Run states

`queued` → `planning` → `running` → `awaiting_review` → `completed`, `rejected`, or `needs_investigation`.

A run can also end in `needs_investigation` when the swarm cannot finish, `failed` when time runs out, or `cancelled`. Errors have a stable `code` and a safe message.
