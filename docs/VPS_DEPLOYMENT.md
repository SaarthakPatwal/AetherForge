# Single-VPS Docker Compose deployment

**Status:** The Compose stack, including the controlled runner, was built and smoke-tested locally as a separate project with disposable credentials. It has not been installed on an actual VPS. It remains a private demo deployment until authentication, TLS, generalized repair, and recovery controls are complete.

## Optional public single-user edge

`compose.public.yaml` adds a Caddy HTTPS reverse proxy in front of the API. It removes the API's loopback host port in the merged Compose configuration, so the edge is the only host ingress. Caddy requires Basic authentication for every path, including the dashboards and API, and removes the browser's `Authorization` header before proxying. It persists certificate data in a named volume. This is a **single trusted user** gate; it is not application-native multi-user identity or authorization.

On a VPS with a domain pointed at it and ports 80/443 open, set `AETHERFORGE_PUBLIC_DOMAIN` and `AETHERFORGE_EDGE_AUTH_FILE=./secrets/edge_auth.caddy` in the ignored `.env.vps`. Create the private auth snippet from `infra/edge/auth.example.caddy`. Generate a password hash interactively, without putting the plaintext password in a command argument or Git history:

```bash
docker run --rm -it caddy:2.10.2-alpine caddy hash-password --algorithm argon2id
```

Enter the password at the hidden prompt, copy the resulting hash into the snippet after a chosen username, and restrict the file to the deployment account (`chmod 600`). Start and inspect the merged profile:

```bash
docker compose --env-file .env.vps -f compose.vps.yaml -f compose.public.yaml config --quiet
docker compose --env-file .env.vps -f compose.vps.yaml -f compose.public.yaml up -d --build --wait
```

Open `https://your-domain/dashboard/` and authenticate in the browser. Caddy can obtain and renew a public certificate when DNS and port access are correctly configured. Keep the OpenAI key and database password in the existing mounted secret files. The app still uses one configured demo owner; do not offer self-service sign-up or multi-tenant access with this profile.

The edge was tested locally with dummy credentials and a local TLS certificate: anonymous and wrong credentials returned 401, correct credentials returned 200, and the upstream received no Basic Authorization header. The merged Compose configuration showed no direct API host port. This does not verify a public certificate, firewall, VPS recovery, backups, or live OpenAI requests.

## Components and boundaries

| Component | Role | Network and access |
| --- | --- | --- |
| PostgreSQL 18.7 | Durable run and evidence records | Internal Docker network only; no host port. |
| Migration job | Applies Alembic migrations before services start | Internal network; exits after success. |
| FastAPI/dashboard | Run submission, inspection, evidence, and human review | Internal database network plus front network; binds only to `127.0.0.1` on the VPS. |
| Worker | Runs both swarms and calls OpenAI | Internal database network plus separate model-egress network; no public port. |
| Fixed runner | Runs only recorded reference fixes, identified by case and hash | Separate internal runner network; no public port, database secret, OpenAI key, or Docker socket. |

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

The Compose file makes API and worker startup depend on a successful migration job. The container image installs locked runtime dependencies and copies the application, the core package, the bundled cases, and Alembic files. Seed the controlled demo data before submitting runs:

```bash
docker compose --env-file .env.vps -f compose.vps.yaml run --rm worker .venv/bin/python -m aetherforge_api.seed_repositories
docker compose --env-file .env.vps -f compose.vps.yaml run --rm worker .venv/bin/python -m aetherforge_api.seed_agents
```

From your own computer, open an SSH tunnel (`user` and `vps-host` are placeholders):

```bash
ssh -L 8000:127.0.0.1:8000 user@vps-host
```

Then open `http://127.0.0.1:8000/dashboard/` locally. A public URL requires real authentication, HTTPS, and an explicit production security review.

## Status and limits

An earlier version of this stack was built and smoke-tested locally with disposable credentials. **The images have not been rebuilt and tested since the swarm runtime was unified**, and the stack has never run on a real VPS or made a live OpenAI request.

The worker here has no Docker access, so it verifies patches through the fixed runner, which accepts only the two recorded fixes. A new patch written by a model is therefore stopped, not executed, in this profile. Repository source stays on the host unless `AETHERFORGE_ALLOW_SOURCE_EGRESS=true`.

Public sign-in, backups, and monitoring are still missing. See [Security](SECURITY.md).

References: [Docker Compose production guidance](https://docs.docker.com/compose/how-tos/production/), [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/), [Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/), [Caddy Basic authentication](https://caddyserver.com/docs/caddyfile/directives/basic_auth), and [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https).
