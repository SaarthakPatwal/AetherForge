# Single-VPS Docker Compose deployment

**Status:** The Compose stack, including the controlled runner, was built and smoke-tested locally as a separate project with disposable credentials. It has not been installed on an actual VPS. It remains a private demo deployment until authentication, TLS, generalized repair, and recovery controls are complete.

## Components and boundaries

| Component | Role | Network and access |
| --- | --- | --- |
| PostgreSQL 18.7 | Durable run and evidence records | Internal Docker network only; no host port. |
| Migration job | Applies Alembic migrations before services start | Internal network; exits after success. |
| FastAPI/dashboard | Run submission, inspection, evidence, and human review | Internal database network plus front network; binds only to `127.0.0.1` on the VPS. |
| Worker | OpenAI planning and existing repository inspection | Internal database network plus separate model-egress network; no public port. |
| Fixed runner | Executes only the bundled pagination fixture with its known source hash | Separate internal runner network; no public port, database secret, OpenAI key, or Docker socket. |

The API, worker, and runner use nonroot users, read-only root filesystems, dropped Linux capabilities, `no-new-privileges`, and temporary filesystems for `/tmp`. The runner also has CPU, memory, and process limits. Secrets are mounted only into services that need them. The OpenAI key is granted to the worker only. The database volume persists across restarts.

## VPS setup

Install Docker Engine with Compose on a Linux VPS, clone this repository, and use a firewall that blocks direct access to the API port. Copy `.env.vps.example` to `.env.vps` and choose a supported OpenAI API model ID. Configure the allowlisted public GitHub repository IDs in that ignored file. Keep the API port bound to loopback as defined in `compose.vps.yaml`.

Create a `secrets/` directory owned by the deployment account. Store the PostgreSQL password in `secrets/postgres_password.txt` and the OpenAI API key in `secrets/openai_api_key.txt`. Do not put either value in `.env.vps`, Git, command arguments, or logs. The directory should be accessible only to the deployment account and Docker daemon; the mounted files must remain readable to the unprivileged application containers. Docker Compose mounts the files at `/run/secrets/` only for explicitly listed services. Rotate both values according to the VPS operations policy.

Start the private demo stack from the repository root:

```bash
docker compose --env-file .env.vps -f compose.vps.yaml config -q
docker compose --env-file .env.vps -f compose.vps.yaml up -d --build --wait
docker compose --env-file .env.vps -f compose.vps.yaml exec api .venv/bin/alembic current
curl --fail http://127.0.0.1:8000/health/ready
```

The Compose file makes API and worker startup depend on a successful migration job. The container image installs locked runtime dependencies and copies only application code, core package, and Alembic files. Seed the controlled demo data before submitting runs:

```bash
docker compose --env-file .env.vps -f compose.vps.yaml run --rm worker .venv/bin/python -m aetherforge_api.seed_repositories
docker compose --env-file .env.vps -f compose.vps.yaml run --rm worker .venv/bin/python -m aetherforge_api.seed_agents
```

From your own computer, open an SSH tunnel (`user` and `vps-host` are placeholders):

```bash
ssh -L 8000:127.0.0.1:8000 user@vps-host
```

Then open `http://127.0.0.1:8000/dashboard/` locally. A public URL requires real authentication, HTTPS, and an explicit production security review.

## Verified locally

An isolated Compose project with dummy secrets built the API and runner images, started PostgreSQL, applied migration `c8e14b9a37fd`, started the OpenAI-configured worker without making a provider request, and returned `ready` from `/health/ready` plus HTTP 200 from `/dashboard/`. The worker called the separate fixed runner and verified the bundled pagination case: baseline exit 1 and patched exit 0. The runner had no application secrets. The smoke stack was separate from the normal development Compose project.

## Known limits

The fixed runner now compares both the request and its bundled source file with a pinned hash. A changed fixture or a request containing a command is rejected. The full local suite passed (220 tests).

No live OpenAI request was made because no usable API key is configured in this workspace. The fixed runner accepts no source code, diff, or command from clients; it checks a known fixture hash and runs one bundled task. It is not a general sandbox for arbitrary repositories. The controlled case now records a separate local policy review. The VPS stack leaves OpenAI review disabled because it would send repository-derived diffs and test output to the provider. The worker recovers overdue active runs after restart, but lacks a heartbeat and live VPS recovery drill. General model-generated repair, public user authentication, backup/restore drills, and fine-tuning remain future work. This private demo stack is a deployment foundation, not a complete production release.

The hosted test record currently identifies the pinned Python **base** image used to build the runner. It does not identify an immutable digest of the complete derived runner image. Record and pin the complete runner artifact before treating hosted evidence as reproducible release evidence.

References: [Docker Compose production guidance](https://docs.docker.com/compose/how-tos/production/), [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/), and [Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/).
