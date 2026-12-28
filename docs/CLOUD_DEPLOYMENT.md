# Split-cloud controlled demo

**Status:** Superseded by the [zero-upfront Vercel + Neon + GitHub Actions plan](ZERO_UPFRONT_DEPLOYMENT.md). This Google Cloud Run plan is retained as a future option. No public deployment has been verified yet.

This plan follows the user-supplied deployment guide with corrections for the actual repository. It hosts the **single-owner controlled demo**, not a general repository repair service or a multi-user product.

| Component | Host | Role |
| --- | --- | --- |
| FastAPI and bundled dashboards | Vercel Python Function | Serves `/dashboard/`, `/risk-demo/`, and the API behind one shared demo login. |
| PostgreSQL | Neon | Stores runs, registry cards, evidence, and review decisions. |
| Worker | Cloud Run Job | Claims at most one queued run with `python -m aetherforge_api.worker --once`. |
| Fixed runner | Private Cloud Run service | Verifies only the bundled pagination repair fixture. |
| Setup | Cloud Run Job | Applies Alembic migrations and seeds the approved repository and demo agents. |

The API and worker coordinate through PostgreSQL. There is no request from Vercel directly to the worker. Until an authenticated job trigger is implemented, the owner must execute the worker job manually after submitting each run. The model planner remains `fake` for the first smoke test; live OpenAI and adapter serving are separate verification milestones.

## Repository preparation

- `vercel_app.py` exposes the API through `BasicAuthGate`; Vercel uses `[tool.vercel]` in `pyproject.toml` to find it. The login must be configured with `APP_USER` and a long `APP_PASSWORD` in Vercel's project settings. This is one shared demo login, not user accounts.
- `.vercelignore` excludes local secrets, tests, training assets, and other files the web function does not need. The dashboards and `evaluation/risk_cases.json` stay included.
- The worker sets `AETHERFORGE_FIXED_RUNNER_AUTH=google` only in Cloud Run. It obtains an ID token from the Google metadata server for the runner URL. Local Docker development keeps the default `none` mode. Grant the worker service account `roles/run.invoker` on the private runner.
- The API image already contains the migration files, bundled fixture, and worker command. The runner image contains the fixed verification code and no database or model secret.

## Owner prerequisites

1. Create a Google Cloud project, enable billing, and set a budget alert. Enable Cloud Run, Artifact Registry, and Secret Manager. Store the Neon password in Secret Manager and grant only the API/worker/setup identities that need it access.
2. Create a Neon PostgreSQL database and retain its host, database, user, and password privately. Use TLS (`PGSSLMODE=require`). Check the current Free plan allowances before deploying.
3. Create a Vercel project from this repository on a personal Hobby account, if its terms fit the demo. Configure `APP_USER`, `APP_PASSWORD`, and the PostgreSQL settings in Vercel project environment variables. Never commit or paste passwords into chat.
4. Build and publish `Dockerfile.api` and `Dockerfile.runner` images in Google Artifact Registry. Deploy the runner with unauthenticated access disabled, then grant the worker service account permission to invoke it.
5. Deploy and **execute** a setup job from the API image to apply migrations and seed the allowlisted repository and demo agents. A job definition by itself does not perform setup.
6. Deploy the worker job using `--once`, the Neon settings, the runner URL, and `AETHERFORGE_FIXED_RUNNER_AUTH=google`. Set the planner to `fake` for the first end-to-end run.
7. Deploy the Vercel API and dashboard. Test an anonymous request (401), a correct login, `/health/ready`, the risk demo, then the exact bundled pagination objective. Execute the Cloud Run worker job once and confirm failed baseline, passing patched test, proposed diff, and human review state.

The API image uses `/app/.venv/bin/python`; the runner listens on port `8080`. Vercel builds from the repository root. Configure its Python version as 3.14, matching `.python-version`. Cloud Run services receive an HTTPS URL without a purchased domain.

## Boundaries to keep visible

- The current user experience needs a manual worker-job execution for each repair run. Automating this requires a narrowly authorized Cloud Run Jobs API trigger and tests for duplicate submissions and failure recovery.
- One shared login and one demo owner do not isolate multiple users. Do not accept arbitrary visitor repositories or give untrusted users this login.
- The hosted runner verifies a pinned fixture, not arbitrary repository code. Approval records a decision but does not merge a patch.
- A free-plan label is not a zero-cost guarantee. Cloud billing, image storage, egress, build minutes, and provider limits need monitoring.
- No public deployment or live OpenAI response has been verified yet. Update this page with the observed URLs, checks, and costs after a real deployment, without recording credentials.

References: [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), [Cloud Run jobs](https://docs.cloud.google.com/run/docs/execute/jobs), [Cloud Run service authentication](https://docs.cloud.google.com/run/docs/authenticating/service-to-service), [Google Cloud Free Program](https://docs.cloud.google.com/free/docs/free-cloud-features), and [Neon plans](https://neon.com/docs/introduction/plans).
