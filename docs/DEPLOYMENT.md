# Run AetherForge locally

You need Python 3.14, [uv](https://docs.astral.sh/uv/), and Docker Desktop. [Ollama](https://ollama.com) is optional and enables the AI agents.

## Set up once

Copy `.env.example` to `.env` and choose a local database password. Then run:

```powershell
uv sync --locked
```

```powershell
docker compose up -d --wait
```

```powershell
uv run alembic upgrade head
```

```powershell
$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
```

```powershell
uv run python -m aetherforge_api.seed_repositories
```

```powershell
uv run python -m aetherforge_api.seed_agents
```

`PYTHONPATH` applies to one terminal window, so set it in each new one. Run both seed commands again after an update.

## Turn on the AI agents (optional)

Without a model, risk runs use rule-based agents and repair can only replay two recorded fixes. To use a local model, download it (about 4.9 GB) and set two values in `.env`:

```powershell
ollama pull llama3.1:8b
```

```text
AETHERFORGE_MODEL_PROVIDER=ollama
AETHERFORGE_MODEL_NAME=llama3.1:8b
```

On a computer with 16 GB of memory, close Ollama and start it from a terminal without its prompt cache. The cache otherwise grows by several gigabytes over a long session:

```powershell
$env:LLAMA_ARG_CACHE_RAM = "0"; ollama serve
```

See [Models](MODEL_INTEGRATION.md) for hosted providers and the fine-tuned router.

## More options

- **Groq (hosted, free plan):** set `AETHERFORGE_MODEL_PROVIDER=groq`, `AETHERFORGE_MODEL_NAME=openai/gpt-oss-20b`, and `GROQ_API_KEY` in `.env`. It [explained code better than the small local model](EVALUATION.md#four-questions-read-by-hand). A question uses about 9 to 15 of the 100 requests a day seen on the free plan, and code from the repository goes to Groq if you allow it.
- **Search by meaning:** run `ollama pull nomic-embed-text` (about 274 MB) and set `AETHERFORGE_EMBEDDING_MODEL=nomic-embed-text` in `.env`. Recommended if you ask in plain words: it [finds the right file more often](EVALUATION.md#does-search-by-meaning-help).
- **Your own projects:** see [Local projects](LOCAL_PROJECTS.md).
- **Accounts:** set the `AETHERFORGE_AUTH_MODE` settings shown in `.env.example`.

After pulling new code, run `uv run alembic upgrade head` and both seed commands again, then restart the API and the worker.

## Start it

Use two terminals, both with `PYTHONPATH` set.

```powershell
uv run uvicorn aetherforge_api.main:app
```

```powershell
uv run python -m aetherforge_api.worker
```

Open <http://127.0.0.1:8000/>. A submitted run stays **Queued** until the worker is running. If the worker stops during a run, start it again: it continues that run within about 45 seconds.

## Changing the screen

The dashboard is written in TypeScript in `apps/web/src`. The compiled files are committed, so running AetherForge needs no Node. After editing the source, with Node installed:

```powershell
npm ci --prefix apps/web
```

```powershell
npm run build --prefix apps/web
```

`index.html` and `style.css` are edited directly in `apps/api/src/aetherforge_api/dashboard`. GitHub checks that the compiled files match the source.

## Hosting

The live website runs on Azure. See [Host AetherForge on Azure](AZURE_DEPLOYMENT.md), and read what is missing in [Security](SECURITY.md) before opening it to more people.

## Components and licences

| Component | Licence |
| --- | --- |
| FastAPI, Pydantic, SQLAlchemy, Alembic | MIT |
| Uvicorn | BSD-3-Clause |
| Psycopg | LGPL-3.0 |
| OpenAI Python SDK (client for all hosted providers) | Apache-2.0 |
| PostgreSQL | PostgreSQL Licence |
| Transformers, PEFT, Accelerate, Qwen2.5-0.5B-Instruct (training) | Apache-2.0 |
| PyTorch (training) | BSD-3-Clause |
| Llama 3.1 8B (optional local model) | Llama 3.1 Community License |

This is a summary. Confirm each licence before you distribute a product.
