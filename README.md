# AetherForge

**Agent swarm orchestration for evidence-backed software engineering.**

AetherForge explores a practical question: **can a platform assemble the right temporary team of specialized agents for a task, verify their work, and keep a human in control?** In the target system, agents advertise versioned capabilities and permitted tools in a marketplace. A coordinator turns an objective into tasks, recruits suitable specialists, exchanges typed findings, adds or replaces expertise when needed, checks evidence and tests, asks for a human decision, then dissolves the team. The run history remains auditable.

The primary application is **authorized Python repository repair**. A separate **synthetic enterprise-risk investigation** demonstrates how a different objective recruits a different team. The model track trains and benchmarks lightweight adapters before they can be registered as improved agent versions; training never grants an agent authority to use new tools or evidence. AetherForge is inspired by the agent marketplace problem in the Wells Fargo CodeITOn UC09 brief; the risk cases here are fictional and contain no customer data. The full marketplace and adaptive runtime are the project direction, not a claim about today's implementation.

## What works today

| Area | Implemented now | Boundary |
| --- | --- | --- |
| Agent coordination | Capability cards, a PostgreSQL registry, task plans, dependencies, assignments, run events, and a polling worker | The repair worker follows a bounded controlled workflow; it is not a general adaptive scheduler |
| Repository repair | Authorized public-repository inspection, evidence references, a verified bundled repair, baseline and patched test records, advisory review, and a human decision | Arbitrary visitor repositories are not yet patched or executed |
| Synthetic risk swarm | Different four-agent teams for incident and policy cases, typed finding exchange, approved-evidence checks, one backup-agent attempt, contradictions, audit entries, and a human-review boundary | This deterministic demo is separate from the persistent repair worker; its decisions are not stored |
| Model work | Optional OpenAI or OpenRouter planning adapters and an offline LoRA routing experiment | Live provider use is unverified; the trained adapter is not served by the application |
| Deployment | Local Docker Compose stack and an isolated, read-only public-demo image tested over HTTP | No public demo URL or hosted full stack has been verified |

This is an engineering prototype with explicit limits, not an autonomous code-merging service or a production risk-assessment system. See [current progress](docs/PROGRESS.md).

## How the two demonstrations work

**Controlled repository repair**

1. A developer selects an approved repository and submits an objective with run limits.
2. The API records the run in PostgreSQL. A worker claims it and produces a plan of dependent tasks.
3. The registry selects available agents by required capability. Read-only inspection pins source references to a Git commit.
4. For the bundled repair case, the system records a proposed diff, baseline and patched test outcomes from a restricted runner, and an independent advisory review.
5. The dashboard shows the plan, events, evidence, patch, tests, and review. A human approves, rejects, or requests investigation. Approval does not apply, merge, or deploy the patch.

**Synthetic risk investigation**

A fictional incident or policy case selects a different specialist team from a local registry. Agents pass typed findings to later agents. The coordinator rejects unapproved citations, reports contradictions and unanswered questions, tries one backup after an agent execution failure, and returns a provisional report for human review. The public page accepts no user-supplied evidence or repository.

These paths demonstrate parts of the same *intended* platform, but they do not yet share one general orchestration runtime.

## System design

```mermaid
flowchart LR
    User[Developer] --> API[FastAPI and dashboard]
    API --> DB[(PostgreSQL)]
    DB --> Worker[Run worker]
    Worker --> Registry[Capability registry]
    Worker --> Inspect[Approved repository inspection]
    Worker --> Runner[Fixed-scope test runner]
    Worker --> Review[Advisory review]
    Review --> Human[Human decision]
    Case[Fictional risk case] --> Risk[Deterministic risk coordinator]
    Risk --> Team[Temporary specialist team]
    Team --> Report[Evidence-backed report]
    Report --> Human
```

The API validates inputs and serves run history. PostgreSQL stores tasks, assignments, evidence metadata, events, and decisions. The worker performs bounded steps outside the HTTP request. The fixed runner has no application secrets or Docker socket. The public risk demo runs without a database or model key. [Architecture](docs/ARCHITECTURE.md) and [security boundaries](docs/SECURITY.md) provide the detailed design.

## Fine-tuning experiment

The project includes a **real LoRA adapter**, trained on 48 project-authored fictional examples to select risk capabilities, route approved evidence IDs, and return a review status. Whole case families are separated into train, validation, and held-out test splits. The selected 80-step adapter scored **8/8 fully correct** on the small held-out synthetic test, compared with **0/8 schema-valid outputs** from the base model under the same generation budget.

That result is narrow: the data is small and templated, and one validation prediction cited unapproved evidence. The coordinator therefore enforces evidence authorization independently of model output. The adapter is versioned and reproducible, but **is not integrated into live agent routing or repository repair**. Broader evaluation and runtime integration are next research steps. See [training and benchmark details](training/README.md).

## Repository layout

```text
AetherForge/
├── apps/api/                 FastAPI routes, worker, migrations, dashboards
├── packages/aetherforge_core/ Domain contracts and synthetic swarm logic
├── evaluation/               Controlled repair fixtures and fictional risk cases
├── training/                 Data preparation, adapter, predictions, reports
├── tests/                    Unit, integration, browser, and Docker checks
├── infra/edge/               Optional HTTPS single-user edge
├── docs/                     Design, security, evaluation, deployment, progress
├── .github/workflows/ci.yml  Automated verification workflow
├── Dockerfile.api             Main API and worker image
├── Dockerfile.runner          Fixed-scope test runner image
├── Dockerfile.demo            Isolated read-only public demo image
├── compose*.yaml              Local and VPS service definitions
├── render.yaml                Earlier optional showcase blueprint
├── pyproject.toml             Python dependencies and tool settings
└── uv.lock                    Reproducible dependency lockfile
```

## Try the public demo locally

The separate demo needs Docker but **no PostgreSQL, API key, or secrets**:

```bash
docker build -f Dockerfile.demo -t aetherforge-demo .
docker run --rm -p 127.0.0.1:10000:10000 aetherforge-demo
```

Open `http://127.0.0.1:10000/`. The two fictional cases show recruited agents, cited findings, contradictions, and an audit trail. The [public demo guide](docs/PUBLIC_DEMO.md) explains its hosting configuration. A live link will be added only after publication and verification.

To run the controlled repair stack, follow the [local deployment guide](docs/DEPLOYMENT.md). The selected [zero-upfront hosted demo plan](docs/ZERO_UPFRONT_DEPLOYMENT.md) uses Vercel, Neon, and a manually started GitHub Actions worker; it has not been verified online. The [Cloud Run](docs/CLOUD_DEPLOYMENT.md) and [VPS](docs/VPS_DEPLOYMENT.md) guides remain optional deployment references.

To opt into online planning on your computer, see the [OpenRouter setup guide](docs/OPENROUTER_LOCAL.md). The default planner remains deterministic until a provider and private key are configured.

## Technology and verification

- **Application:** Python 3.14, FastAPI, Pydantic, PostgreSQL, SQLAlchemy, Alembic, Psycopg, and `uv`.
- **Coordination and UI:** typed Python contracts, PostgreSQL run state and row locking, Server-Sent Events, and dependency-free HTML/JavaScript dashboards.
- **Model experiment:** PyTorch, Transformers, PEFT, and a pinned Qwen2.5-0.5B-Instruct base model in a separate Python 3.13 training environment.
- **Quality and infrastructure:** Ruff, Pyright, pytest, Chromium browser checks, Docker, Docker Compose, and GitHub Actions.

The complete local Python, browser, and Docker suite last passed **235 tests**. The two bundled repair evaluations failed their baseline checks and passed after their known patches; that measures the controlled verifier, **not** autonomous model repair. See the [evaluation plan and evidence](docs/EVALUATION.md).

## Next milestones

1. Generalize safe patch generation and verification for a small set of authorized Python repositories.
2. Connect the repair and risk paths to a reusable, persistent, bounded agent scheduler; measure dynamic recruitment and recovery against fixed workflows.
3. Evaluate the routing adapter on broader held-out cases, then benchmark a specialized Python-repair adapter against its base model before any runtime registration.
4. Verify a public demo deployment and document its live behavior separately from the full local repair stack.

Further ideas such as semantic agent ranking, retrieval, learned routing, and multi-user hosting remain research or product extensions rather than claims about the current system.
