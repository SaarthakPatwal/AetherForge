# Free hosted deployment: Vercel, Neon, GitHub Actions, and Groq

**Status:** prepared and tested locally. No hosted deployment has been verified yet.

| Component | Host | Purpose |
| --- | --- | --- |
| API and dashboard | Vercel Hobby | Sign-in, submissions, results |
| PostgreSQL | Neon Free | All run records |
| Worker and test sandbox | GitHub Actions on this public repository | Runs queued work, then stops |
| Language model | Groq free plan (optional) | The model-backed agents |
| Fine-tuned router | Inside the worker job (optional) | Proposes risk specialists |

Check each provider's current limits before relying on them. GitHub limits Actions to work related to the software project; a small demo you control is the intended scale here, not a public service backend.

Never put a key or connection string in Git or in chat.

## 1. Database

In Neon, create a project and copy two connection strings from **Connect**: with pooling **on** (for Vercel) and with pooling **off** (for GitHub).

## 2. GitHub

Under **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `NEON_DIRECT_URL` | The direct (unpooled) connection string |
| Secret | `GROQ_API_KEY` | Your Groq key |
| Variable | `AETHERFORGE_MODEL_PROVIDER` | `groq` (leave unset for rule-based agents) |
| Variable | `AETHERFORGE_MODEL_NAME` | `openai/gpt-oss-20b` |
| Variable | `AETHERFORGE_ALLOW_SOURCE_EGRESS` | `true` only if Groq may read code: the bundled source, test output, and the public repositories people ask about |
| Variable | `AETHERFORGE_USE_ADAPTER` | `true` to use the fine-tuned router (adds a few minutes to each job) |

Then run **Actions → Hosted controlled demo → Run workflow → `setup`**. It applies migrations and seeds the agents and repository. Run it again after any change that adds a migration.

## 3. Vercel

Import the repository and add these Production variables, then deploy:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | The pooled connection string |
| `AETHERFORGE_DATABASE_POOL_MODE` | `serverless` |
| `AETHERFORGE_DEMO_OWNER_SUBJECT` | `hosted-demo` |
| `AETHERFORGE_MODEL_PROVIDER`, `AETHERFORGE_MODEL_NAME` | Same as GitHub, so the dashboard reports them correctly |
| `GROQ_API_KEY` | Required whenever the provider above is `groq` |

Then choose **one** sign-in style:

- **One shared login:** `APP_USER` and `APP_PASSWORD`.
- **Separate accounts:** `AETHERFORGE_AUTH_MODE=accounts`, `AETHERFORGE_SESSION_SECRET` (32 or more random characters), `AETHERFORGE_SIGNUP_CODE` (give it only to people you invite), and optionally `AETHERFORGE_DAILY_RUN_LIMIT` (default 20).

## 4. Start the worker automatically (optional)

Create a fine-grained GitHub token limited to this repository with **Actions: Read and write**, and add to Vercel:

| Name | Value |
| --- | --- |
| `AETHERFORGE_WORKER_DISPATCH_TOKEN` | The token |
| `AETHERFORGE_WORKER_DISPATCH_REPOSITORY` | `owner/name` |

Without it, run the `run-worker` operation by hand after submitting. Either way a run waits while the job starts.

## 5. Check it

- `/health/ready` reports ready.
- Signing in opens the dashboard; signed-out API requests are refused.
- A question about a public repository, a risk case and the pagination repair all reach **Needs your decision**.

The worker job signs its GitHub downloads with the token Actions provides, so no extra secret is needed for repository questions.

## Limits

- Hosted repair covers only the bundled cases. [Local projects](LOCAL_PROJECTS.md) stay on your computer.
- There is no password reset or account management screen.
- Free model plans allow few requests a minute and a day. One repository question uses about a dozen.
- Visitors need the shared login or an invite code. There is no public, sign-in-free view of repository questions.

References: [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), [Neon connection pooling](https://neon.com/docs/connect/connection-pooling), [GitHub manual workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow), [Groq rate limits](https://console.groq.com/docs/rate-limits).
