<p align="center">
  <img src="docs/images/banner.svg" alt="AetherForge: a purpose-built team of AI agents for every objective" width="100%">
</p>

<p align="center">
  <a href="https://github.com/SaarthakPatwal/AetherForge/actions/workflows/ci.yml"><img src="https://github.com/SaarthakPatwal/AetherForge/actions/workflows/ci.yml/badge.svg" alt="Test status"></a>
  <img src="https://img.shields.io/badge/Python-3.14-8f2744" alt="Python 3.14">
  <img src="https://img.shields.io/badge/FastAPI-async_API-8f2744" alt="FastAPI">
  <img src="https://img.shields.io/badge/PostgreSQL-queue_%2B_state-8f2744" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/TypeScript-dashboard-8f2744" alt="TypeScript">
  <img src="https://img.shields.io/badge/Azure-Container_Apps-8f2744" alt="Azure Container Apps">
</p>

<p align="center">
  <a href="https://aetherforge.wonderfulsea-4cfddd08.indonesiacentral.azurecontainerapps.io/dashboard/"><b>Live site</b></a> (invite only) ·
  <a href="#how-a-team-works"><b>How it works</b></a> ·
  <a href="#architecture"><b>Architecture</b></a> ·
  <a href="#measured-results"><b>Results</b></a> ·
  <a href="#run-it-yourself"><b>Run it</b></a>
</p>

**AetherForge is a multi-agent orchestration engine that forms a temporary, purpose-built team of AI agents for each objective, governs how they collaborate, and dissolves the team once a person has made the decision.**

Most agent systems wire a fixed crew to a fixed task. Here, the team itself is computed. AetherForge turns an objective into a graph of dependent tasks, scores a registry of 35 specialists to staff each one, and runs independent work in parallel. The team then reshapes itself as it learns: it recruits expertise it lacks, replaces members that fail, and sends disputed work back for another attempt.

Autonomy stops where accountability begins. Citations are checked against what the agents really read, a separate agent challenges the conclusion, and only a person can approve it.

![A finished run: the question, the answer, its confidence, and the live trace of seven agents](docs/images/answer.png)

<p align="center"><sub>A real run on <code>pallets/itsdangerous</code>: seven agents, 16 model and tool calls, 57 seconds, waiting for a person's decision.</sub></p>

## Engineering highlights

| Capability | How it works |
| --- | --- |
| **Teams composed at run time** | Agents publish capability cards. The engine ranks candidates on specialization, reasoning ability, and track record, and stores the reason for every choice. |
| **Self-healing execution** | A failed agent is replaced by a different one, a missing skill is recruited mid-run, and rejected work is redone, all within strict limits. |
| **Crash-safe by design** | Every step is committed to PostgreSQL. A new worker resumes an interrupted run, and a fencing token locks the old one out. Tests cut the worker off after *every single database write* and compare the results. |
| **Evidence over eloquence** | An agent cannot cite a source the team has not seen. If an answer names an unread file, the team opens it and answers again. |
| **Governed by code, not by prompts** | Permissions, budgets, patch policy, and the final state live in ordinary code that no model can change. |
| **Isolated execution** | Generated patches run only in a disposable container with no network, no privileges, and a read-only file system. |
| **Model-agnostic** | Ollama, Groq, OpenAI, and OpenRouter share one schema-validated gateway. Rule-based agents take over when a model fails. |
| **Fully observable** | A live task graph, a streamed trace, token and call usage, and a complete audit trail for each run. |

The orchestration engine is written from scratch, without an agent framework, and has no web, database, or provider code in it.

## How a team works

```mermaid
flowchart TD
    O([Objective]) --> P[Plan a graph of dependent tasks]
    P --> R[Recruit the best available specialist for each task]
    R --> W[Work in parallel and share cited findings]
    W --> V{Engine checks citations,<br/>permissions, and limits}
    V -->|skill missing: recruit| R
    V -->|agent failed: replace| R
    V -->|accepted| C[A separate agent challenges the result]
    C -->|disputed: rework| R
    C -->|ready| H{{A person decides}}
    H -->|approve or reject| D([Team dissolved, record kept])
    H -->|investigate further| N([New team, with the person's feedback])

    classDef person fill:#8f2744,stroke:#e0718f,color:#ffffff
    class H person
```

### Watch a team adapt

In this run, the Incident Analyst was made to fail on purpose. Nobody restarted anything:

<p align="center">
  <img src="docs/images/adapting-team.png" alt="Task graph of a run in which one agent was replaced and two tasks were added" width="620">
</p>

1. The coordinator staffed two specialists for the signal, and the **Incident Analyst failed**. A backup (↻) took over its task.
2. The Control Tester noticed that the records name connected systems and **recruited a Relationship Mapper** that was not in the plan. Dashed boxes were added during the run.
3. The Evidence Challenger found two records that **contradict each other**, so the insight went back to be revised.
4. The final report showed the contradiction, named the open questions, and **lowered its own confidence** because of both events.

## One engine, three kinds of work

| Workflow | What the team delivers |
| --- | --- |
| **Codebase investigation** | Give it a public Python repository and a question. Specialists search and read one exact commit, study its history and tests, explain the cause, and defend the answer with line-level evidence. |
| **Autonomous code repair** | Agents diagnose a fault, write a patch, prove it in the sandbox against tests that fail before and must pass after, and review the diff. A failed attempt returns to an author with the test output. |
| **Risk investigation** | Specialists examine a fictional incident, reconcile approved records, and produce an insight with its contradictions and open questions. All risk data is invented. |

You can also **bring your own agents** to an investigation: describe a role in plain words, choose whether it may read code, and it joins the team under the same limits as everyone else.

## Architecture

```mermaid
flowchart TB
    U([Person]) -->|objective, decision| UI[Dashboard in TypeScript]
    UI --> API[FastAPI]
    API -.->|live events| UI
    API <--> DB[(PostgreSQL<br/>queue, state, audit trail)]
    DB -->|next run| CO

    subgraph WK [Worker process]
        CO[Coordinator plans the work] --> EN[Swarm engine]
        RG[Registry of 35 agents] --> EN
        EN --> TM[Temporary team]
    end

    EN -->|commits every step| DB
    RT[Fine-tuned router] -.->|suggests specialists| CO
    TM --> GW[Model gateway<br/>Ollama, Groq, OpenAI, OpenRouter]
    TM --> SRC[Read-only source reader]
    TM --> SB[Docker sandbox]

    classDef core fill:#8f2744,stroke:#e0718f,color:#ffffff
    class EN,TM core
```

**What a model may decide, and what it may not:**

| Models propose | Code decides |
| --- | --- |
| Diagnoses, explanations, and patches | Whether a patch is allowed, and whether it passed |
| What to search for and read | Which evidence exists, is visible, and may be cited |
| Which specialists could help | Who is recruited, within which budget |
| Objections to an answer | Final confidence, replacements, escalation, and the end state |

[Architecture](docs/ARCHITECTURE.md) follows a run step by step, and [28 decision records](docs/DECISIONS.md) explain why it is built this way.

### Built with

| Layer | Technology |
| --- | --- |
| Backend | Python 3.14, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Data | PostgreSQL as queue, durable state, vector cache, and audit log |
| AI | Structured tool calling, a LoRA fine-tuned router (Qwen2.5-0.5B), hybrid search by words and embeddings with rank fusion |
| Frontend | TypeScript without a framework, live updates over server-sent events |
| Infrastructure | Docker, Azure Container Apps that scale to zero, Bicep, Neon, GitHub Actions with passwordless deployment |
| Quality | 300 automated tests (unit, integration, browser, and sandbox), strict type checking |

## Measured results

| What was measured | Result |
| --- | --- |
| Unseen bugs repaired and verified in the sandbox | **6 of 6** with a local 8B model, and **6 of 6** with `gpt-oss-20b` |
| Fine-tuned router picks the exact team, 24 handwritten cases | **67%**, against 13% for keyword rules and 8% for the base model |
| Right file in the first three results, 24 plain-language questions | **13** with hybrid search, against 6 with words alone |
| Right file named first, 9 real bug reports, local 8B model | Team **4**, single agent **5**, keyword search **2** |

The last row is there on purpose. With a small model, a team found files no better than a single agent and used 3.6 times the tokens. These are small tests, mostly on cases written for this project, so they show that the system works rather than how it would rank on a benchmark. [Evaluation](docs/EVALUATION.md) has the method, the failures, and the commands to repeat it.

## Run it yourself

You need Python 3.14, [uv](https://docs.astral.sh/uv/), and Docker Desktop. No API key is required: without a model, the rule-based agents run.

Copy `.env.example` to `.env`, choose a database password, and run:

```powershell
uv sync --locked
docker compose up -d --wait
uv run alembic upgrade head
$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
uv run python -m aetherforge_api.seed_repositories
uv run python -m aetherforge_api.seed_agents
uv run uvicorn aetherforge_api.main:app
```

In a second terminal, start the worker, then open <http://127.0.0.1:8000>:

```powershell
$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
uv run python -m aetherforge_api.worker
```

The [local setup guide](docs/DEPLOYMENT.md) adds a local or hosted model, search by meaning, and your own projects. To host it for free, see [Azure deployment](docs/AZURE_DEPLOYMENT.md).

Run the tests with `uv run pytest`. The browser and sandbox tests are opt-in:

```powershell
$env:AETHERFORGE_BROWSER_TESTS = "1"; $env:AETHERFORGE_DOCKER_CASE = "1"; uv run pytest
```

## Scope and limits

- **A person stays in charge.** AetherForge never applies, merges, or deploys a patch. A change suggested during an investigation is labelled untested.
- **Repair is deliberately narrow.** It patches four bundled cases and [local projects you register](docs/LOCAL_PROJECTS.md) with a failing test. Anything else is inspected and handed to a person.
- **Repositories you ask about are never executed.** They are read in memory, and their code goes to a hosted model only if you allow it.
- **The live site is a small demo.** It shares a free model quota and leaves out code repair and search by meaning, which run on your own computer.

[Security](docs/SECURITY.md) lists the boundaries that are enforced and the risks that remain.

## Explore the code

```text
packages/aetherforge_core/   Swarm engine, risk workflow, patch policy, sandbox
apps/api/                    API, worker, agents, migrations, compiled dashboard
apps/web/                    Dashboard source in TypeScript
training/                    Data, training, and benchmark of the fine-tuned router
evaluation/                  Repair cases, risk cases, and measured results
infra/azure/                 Azure infrastructure as code
tests/                       Unit, integration, browser, and sandbox tests
docs/                        Guides and design decisions
```

| Guide | What it covers |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | The life of a run, agent cards, and crash recovery |
| [Models](docs/MODEL_INTEGRATION.md) | Providers, data sharing, and limits on every call |
| [Training](training/README.md) | How the router was fine-tuned and tested |
| [API](docs/API_DESIGN.md) and [data model](docs/DATA_MODEL.md) | Routes and tables |
