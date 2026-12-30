# AetherForge

**A temporary team of AI agents for each objective, with evidence for every claim and a person making the decision.**

Give AetherForge an objective. It works out which skills the job needs, recruits agents from a registry, and lets them share findings, ask for more help, and replace a member that fails. When they finish, a person sees the evidence and decides. The team is then dissolved and its full record is kept.

Three jobs run on the same engine:

- **Questions about a GitHub repository.** Paste a public Python repository link and a question or problem. Agents search and read the code, explain the cause, name the files to change, and challenge their own answer.
- **Python repair.** Agents diagnose a bug, write a patch, test it in a locked-down container, and review it.
- **Risk investigation.** Agents examine a fictional signal, compare approved records, and report an insight together with its contradictions and open questions.

AetherForge is an independent project based on the UC09 Agent Swarm problem statement. All risk data is fictional. It is not affiliated with Wells Fargo.

## What happens in a run

```mermaid
flowchart LR
    O[Objective] --> P[Plan]
    P --> R[Recruit agents by capability]
    R --> W[Agents work and share cited findings]
    W -->|needs a skill, fails, or finds a conflict| R
    W --> H{Person decides}
    H -->|approve or reject| D[Swarm dissolved, record kept]
    H -->|investigate| F[Follow-up swarm]
```

**Repair:** inspect the source → diagnose → write a patch → run the held-out checks before and after → review → person. A patch that fails its tests goes back to an author with the failure output.

**Risk:** route the signal to specialists → retrieve approved records → specialists assess → combine into one insight → challenge it → person. The team changes with the case, and can grow during the run.

An approval is a recorded decision. AetherForge never applies, merges, or deploys a patch.

**Repository question:** download one commit → choose specialists from the question → search and read → explain → challenge → person. The repository is read in memory and never executed, so a suggested change is labelled untested. If an answer names a file nobody opened, the team opens it and answers again. Citations and file names are checked against what was actually read.

With a hosted model, code from the repository is sent to that provider only when `AETHERFORGE_ALLOW_SOURCE_EGRESS=true`. On nine real bug reports with a small local model, [the swarm was not better than one agent](docs/EVALUATION.md). A small local model such as `llama3.1:8b` can name the right file and still explain it wrongly.

## Where AI is used

| Part | How it works |
| --- | --- |
| Diagnosis, patches, patch review, risk assessments, combined insight, challenge | A language model: local through Ollama, or hosted through Groq, OpenAI, or OpenRouter |
| Choosing risk specialists | Keyword rules, or an optional fine-tuned adapter |
| Agent selection, limits, evidence checks, patch policy, tests, confidence, final state | Ordinary code. A model cannot change these |
| Search in a repository | By words; with an optional local embedding model, by meaning too |
| Backups | Rule-based agents take over if a model fails or is not configured |

You can also add **your own agents** to repository questions: write a name and a job in plain words, and tick it when you ask.

The dashboard has three tabs: **Ask** for repository questions, **Agents** for yours and the built-in ones, and **Demos** for repair and risk. It draws the task graph while the team works, labels every agent as **model**, **rules**, or **tool**, and lists each call. If the worker crashes, the next one [continues the run](docs/ARCHITECTURE.md#continuing-after-a-crash) and keeps the finished work.

## Run it

You need Python 3.14, `uv`, and Docker Desktop. [Run AetherForge locally](docs/DEPLOYMENT.md) has every step. It works without an API key; a local Ollama model turns on the AI agents.

## Results so far

| Measured | Result |
| --- | --- |
| Repair by a local 8B model in the real sandbox, bugs never used during development | 6 of 6 |
| Same, on the development cases with varied wording | 9 of 12; the other 3 were handed to a person |
| Same held-out bugs, hosted `gpt-oss-20b` on Groq | 6 of 6 |
| Fine-tuned router, exact team on 24 handwritten cases | 67%, compared with 13% for keyword rules and 8% for the base model |
| Same, on 120 generated test cases | 61%, compared with 7% and 5% |
| Right file named first on 9 real bug reports, `llama3.1:8b` | swarm 4, one agent 5, keyword search 2 |
| Same, right file among three | swarm 6, one agent 6, keyword search 5; the swarm used 3.6 times the tokens of one agent |
| Right file in the first three, 24 questions in plain words, search without an agent | 13 with search by meaning, 6 by words |

[Evaluation](docs/EVALUATION.md) explains the method and the limits.

## What it does not do

- It patches **approved cases only**: four bundled bugs, plus [your own local projects](docs/LOCAL_PROJECTS.md) that you register with a failing test. Other objectives are inspected and handed to a person.
- The [live website](https://aetherforge.wonderfulsea-4cfddd08.indonesiacentral.azurecontainerapps.io/dashboard/) needs an invite code and shares a small free model quota. Code repair and search by meaning work only [on your own computer](docs/DEPLOYMENT.md).
- Accounts are optional and basic: sign-up with an invite code, with no password reset.
- Of the hosted providers, only Groq has been tried with a live account.
- The repair and routing checks are small and were run by the author of the cases. They show that the workflow works, not how well it would do on unfamiliar code.

## Repository layout

```text
apps/api/                   API, worker, compiled dashboard, migrations
apps/web/                   The dashboard's TypeScript source
packages/aetherforge_core/  Swarm engine, risk workflow, patch policy, sandbox
evaluation/                 Approved repair cases, fictional risk cases, evaluation runs
training/                   Data, training, benchmark, and server for the fine-tuned router
tests/                      Unit, integration, browser, and Docker tests
infra/, compose*.yaml, Dockerfile.*   Hosting: Azure is live, the others are untried
```

## Documentation

| Read this | To learn |
| --- | --- |
| [UC09 summary](docs/UC09.md) | How the project answers the problem statement |
| [Architecture](docs/ARCHITECTURE.md) | How a run executes, and what models may decide |
| [Models](docs/MODEL_INTEGRATION.md) | Providers, data sharing, and the router |
| [Security](docs/SECURITY.md) | Enforced boundaries and remaining risks |
| [Evaluation](docs/EVALUATION.md) and [training](training/README.md) | How results were measured |
| [API](docs/API_DESIGN.md), [data model](docs/DATA_MODEL.md), [decisions](docs/DECISIONS.md) | Reference |
| [Hosting on Azure](docs/AZURE_DEPLOYMENT.md) | Free online setup with Azure, Neon, and Groq |
| [Setup and hosting](docs/DEPLOYMENT.md) | Running it locally, and the hosting profiles |

## Tests

```powershell
uv run pytest
```

This needs the local database. Browser and Docker tests are opt-in:

```powershell
$env:AETHERFORGE_BROWSER_TESTS = "1"; $env:AETHERFORGE_DOCKER_CASE = "1"; uv run pytest
```
