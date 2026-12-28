# Architecture

AetherForge runs two very different jobs, Python repair and a fictional risk investigation, on one swarm engine. This page describes the code as it is today.

## The parts

```mermaid
flowchart LR
    Person([Person]) -->|objective, decision| UI[Dashboard]
    UI --> API[FastAPI]
    API <--> DB[(PostgreSQL)]
    DB -->|claims a queued run| Worker
    subgraph Worker[Worker process]
        Coordinator[Coordinator: plan] --> Engine[Swarm engine]
        Engine <--> Registry[Agent registry]
        Engine --> Agents[Temporary team]
    end
    Agents -->|bounded, schema-checked| Model[Language model]
    Coordinator -.->|optional| Router[Fine-tuned router]
    Agents --> Sandbox[Docker sandbox]
    Agents --> Source[Approved source reader]
    Engine -->|every step| DB
```

| Part | Where | Job |
| --- | --- | --- |
| Engine | `packages/aetherforge_core/.../swarm/engine.py` | Runs the plan, chooses agents, enforces every limit |
| Registry | `swarm/registry.py`, table `agent_cards` | Finds and ranks agents by published capability |
| Journal | `apps/api/.../run_journal.py` | Writes each step to PostgreSQL as it happens |
| Risk workflow | `packages/aetherforge_core/.../risk/` | Cases, routing, specialists, report |
| Repair workflow | `apps/api/.../repair_agents.py`, `core/repair/` | Agents, patch policy, sandbox |
| Model gateway | `apps/api/.../model_gateway.py` | One interface to Ollama, Groq, OpenAI, and OpenRouter |
| Worker | `apps/api/.../worker.py` | Claims a run and starts the right workflow |
| Dashboard | `apps/api/.../dashboard/` | Plain HTML and JavaScript over the API |

The core package has no web, database, or provider code. That is why the same engine also runs in memory for tests and the public showcase.

## Agent cards

An agent is a class with an `execute` method and a **card**. The card states its name, version, capabilities, input kinds, output kind, permitted tools, authorization scope, and how it works:

- **model**: it asks a language model and the answer must fit a schema.
- **rules**: fixed code. Most rule agents are backups for a model agent.
- **tool**: it operates one tool, such as the source reader or the sandbox.

`seed_agents` derives the database registry from the executable classes, so the registry cannot list an agent that does not exist. An administrator can deactivate a card or mark it unavailable; the engine then never selects it.

## How a run executes

1. **Submit.** The API validates the request and stores a queued run with limits on time, retries, and calls.
2. **Claim.** The worker locks one queued run with `FOR UPDATE SKIP LOCKED` and sets its deadline.
3. **Plan.** Repair uses a fixed first plan: inspect, diagnose, repair, test, review. Risk asks a router which specialists the signal needs, and code builds the task graph around them.
4. **Recruit.** For each ready task the registry scores every available agent with the right capability: 40% specialization, 30% model-backed, 30% track record (finished tasks and your approve or reject decisions). The reason is stored with the assignment. If a capability is missing, the run stops before any work.
5. **Execute.** The agent sees the objective, approved evidence, and all earlier findings. It can use only the tools on its card.
6. **Exchange.** It returns a typed finding with citations. The engine rejects a finding that cites evidence that is unknown or unapproved.
7. **Adapt.** An agent may request more expertise or send work back. The engine grants this only for permitted capabilities and within the retry limit, and inserts the new tasks before the waiting ones.
8. **Recover.** If an agent fails, the engine selects a different one, within the retry limit.
9. **Stop.** The run ends as `awaiting_review` or `needs_investigation`. It never approves itself.
10. **Decide.** A person approves, rejects, or asks for further investigation, and the swarm is dissolved. A follow-up starts a new swarm with the person's comment.

Tasks whose prerequisites are done may run together, on threads in the worker (`AETHERFORGE_PARALLEL_AGENTS`, default 3, always 1 for a local Ollama model). Agents are chosen and results accepted one at a time in plan order, so the audit trail stays ordered. In the risk workflow this lets specialists assess at the same time; the repair steps depend on each other and stay in sequence.

## What code decides and what a model decides

| Decided by a model | Decided by code |
| --- | --- |
| Diagnosis, patch text, review opinion | Whether a patch is allowed, applied in the sandbox, and verified |
| Specialist assessments, combined insight, severity, disputed claims | Which evidence is visible, valid citations, contradictions, confidence |
| Match of an unclear objective to an approved case | Whether that case exists; clear matches use no model |
| Which risk specialists to propose (optional adapter) | Whether they exist, are available, and are recruited |
| | Limits, replacements, escalation, and the final state |

## Why there is no agent framework or extra service

LangGraph, Redis, ChromaDB, and Celery were considered. The engine needs a dependency graph, retries, and an audit trail, which take a few hundred lines and are fully tested. PostgreSQL already provides the queue and the durable state. The evidence set is small, so there is nothing for a vector database to search. Each of them would add a service to operate without adding a capability that is needed today.

## Known limits

- One worker handles one run at a time, and a run interrupted by a crash fails at its deadline rather than resuming.
- The reviewer and the author use the same model in separate calls. The reviewer does not see the author's reasoning, but the two can share blind spots.
- After a failed attempt the author sees the output of the held-out checks. This helps it repair the code, and it also means a later attempt is not blind.
- The rare model call that matches an unclear objective to a case appears in the audit trail but is outside the run's call budget.
- By default there is one configured owner. Accounts mode adds sign-up, sign-in, and private run history, without password reset or administration screens.
