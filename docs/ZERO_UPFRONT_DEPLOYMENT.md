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

1. In Neon, open **Connect**. With **Connection pooling on**, copy the entire connection string into a temporary private note; this will be Vercel's `DATABASE_URL`. Turn pooling **off** and copy the entire direct string separately; this will be GitHub's `NEON_DIRECT_URL`. Both strings contain the password. Do not paste them in chat or Git. The strings include SSL and channel-binding settings.
2. On GitHub, open **AetherForge → Settings → Secrets and variables → Actions**. Add one repository secret named `NEON_DIRECT_URL` containing the **entire direct connection string**. The workflow derives the numeric repository ID from GitHub's own context and allowlists this public repository. It does not run from pull requests.
3. On GitHub, open **Actions → Hosted controlled demo → Run workflow**, choose `setup`, and wait for success. This applies Alembic migrations and seeds the approved repository and demo agent cards. Running setup more than once is designed to be safe.
4. On Vercel, import this repository from GitHub only after setup succeeds. Keep the repository root as the project root and use the Python 3.14 runtime. Add Production environment variables `APP_USER`, `APP_PASSWORD`, `DATABASE_URL` (the **entire pooled** Neon connection string), `AETHERFORGE_DATABASE_POOL_MODE=serverless`, and `AETHERFORGE_DEMO_OWNER_SUBJECT=hosted-demo`. Do not place the values in tracked files. `vercel.json` sets the Function region to Singapore (`sin1`); deploy after adding the values.
5. Test the assigned Vercel URL: anonymous `/health` should return 401, the correct demo login should open `/dashboard/` and `/risk-demo/`, and `/health/ready` should report ready. Submit the exact pagination objective for the seeded public fixture repository, then manually dispatch `run-worker`. Confirm a proposed diff, failed baseline, passing patched test, and human-review state.

The project uses `vercel_app.py` for the login gate. It removes the Basic Authorization header before requests reach FastAPI. The worker uses the original Docker-constrained evaluation path; it does **not** run arbitrary repository commands. Neon credentials go directly into GitHub Actions and Vercel settings, not through this chat.

## Limits

- The Vercel/Neon/GitHub-hosted flow has not yet been tested online. Keep the README status as unverified until the live checks pass.
- GitHub Actions has included compute for private repositories, with usage limits. Check the account's Actions budget and enable a stop-usage limit before running many jobs. A manually started workflow is slower than an always-on worker.
- The repository used for repair must be public and allowlisted. The owner has confirmed AetherForge is public. The hosted repair run still needs a live verification against the exact bundled fixture at its inspected commit.
- The demo has one shared login and one configured owner. It has no self-service signup, private-repository authorization, general repair sandbox, or live model verification. The default planner and reviewer are deterministic. Human approval does not merge a patch.
- The Google Cloud Run plan remains available in [CLOUD_DEPLOYMENT.md](CLOUD_DEPLOYMENT.md) but is not required for this zero-upfront path.

References: [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), [Vercel Function regions](https://vercel.com/docs/functions/configuring-functions), [Neon connection pooling](https://neon.com/docs/connect/connection-pooling), [GitHub manual workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow), and [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
