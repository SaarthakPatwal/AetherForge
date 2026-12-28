# Zero-upfront hosted demo plan

**Status:** Neon and Vercel accounts exist, but no hosted app or database migration has been verified. Google Cloud is paused because this account requires an activation prepayment.

This is a **single-owner controlled demo**. It does not repair arbitrary repositories or serve independent user accounts.

| Component | Host | Purpose |
| --- | --- | --- |
| FastAPI and bundled dashboards | Vercel Hobby | Authenticated API, `/dashboard/`, and `/risk-demo/`. |
| PostgreSQL | Neon Free, Singapore | Run, agent, evidence, event, and review records. |
| Setup and one-run worker | Manually dispatched GitHub Actions workflow | Migrations, seed data, or one queued repair run. |
| Bundled repair verification | Docker on the standard Ubuntu GitHub runner | Isolated baseline and patched checks for the pinned pagination fixture. |

The API and worker coordinate through Neon; Vercel does not invoke GitHub Actions automatically. After submitting a repair run, the owner manually starts **Hosted controlled demo → run-worker** on GitHub. No always-on worker is hosted. The read-only fictional risk demo runs through the Vercel API without this worker.

## Configure without sharing credentials

1. In Neon, open **Connect**. Record the database name and user privately. Select **pooled** for the Vercel API host (hostname contains `-pooler`) and **direct** for the GitHub Actions migration/worker host. Both hosts refer to the same database. Do not paste a Neon connection string in chat or Git.
2. On GitHub, open **AetherForge → Settings → Secrets and variables → Actions**. Add repository secrets `NEON_DIRECT_HOST`, `NEON_DATABASE`, `NEON_USER`, `NEON_PASSWORD`, and `AETHERFORGE_ALLOWED_GITHUB_REPOSITORIES`. The last value is a JSON list of administrator-approved **public** GitHub repositories with numeric `provider_repo_id` and `display_name`; it must include a repo with the bundled pagination fixture for the repair demonstration. The Actions workflow does not run from pull requests.
3. On GitHub, open **Actions → Hosted controlled demo → Run workflow**, choose `setup`, and wait for success. This applies Alembic migrations and seeds the approved repository and demo agent cards. Running setup more than once is designed to be safe.
4. On Vercel, import this repository from GitHub only after setup succeeds. Keep the repository root as the project root and use the Python 3.14 runtime. Add Production environment variables `APP_USER`, `APP_PASSWORD`, `POSTGRES_HOST` (the **pooled** Neon hostname), `POSTGRES_PORT=5432`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `PGSSLMODE=require`, `PGCHANNELBINDING=require`, `AETHERFORGE_DATABASE_POOL_MODE=serverless`, and `AETHERFORGE_DEMO_OWNER_SUBJECT=hosted-demo`. Do not place the values in tracked files. Set the Vercel Function region to Singapore (`sin1`) and deploy.
5. Test the assigned Vercel URL: anonymous `/health` should return 401, the correct demo login should open `/dashboard/` and `/risk-demo/`, and `/health/ready` should report ready. Submit the exact pagination objective for the seeded public fixture repository, then manually dispatch `run-worker`. Confirm a proposed diff, failed baseline, passing patched test, and human-review state.

The project uses `vercel_app.py` for the login gate. It removes the Basic Authorization header before requests reach FastAPI. The worker uses the original Docker-constrained evaluation path; it does **not** run arbitrary repository commands. Neon credentials go directly into GitHub Actions and Vercel settings, not through this chat.

## Limits

- The Vercel/Neon/GitHub-hosted flow has not yet been tested online. Keep the README status as unverified until the live checks pass.
- GitHub Actions has included compute for private repositories, with usage limits. Check the account's Actions budget and enable a stop-usage limit before running many jobs. A manually started workflow is slower than an always-on worker.
- The repository used for repair must be public and allowlisted. The current repository may be private; if so, the hosted repair run cannot inspect it through the existing unauthenticated GitHub reader. A separate public fixture or an explicit visibility change is required.
- The demo has one shared login and one configured owner. It has no self-service signup, private-repository authorization, general repair sandbox, or live model verification. The default planner and reviewer are deterministic. Human approval does not merge a patch.
- The Google Cloud Run plan remains available in [CLOUD_DEPLOYMENT.md](CLOUD_DEPLOYMENT.md) but is not required for this zero-upfront path.

References: [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), [Vercel Function regions](https://vercel.com/docs/functions/configuring-functions), [Neon connection pooling](https://neon.com/docs/connect/connection-pooling), [GitHub manual workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow), and [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
