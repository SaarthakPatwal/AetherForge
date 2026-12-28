# Public portfolio demo

The public AetherForge showcase runs only the **fictional, read-only risk investigation**. It serves the existing browser page and synthetic case API with a dedicated `public_demo.py` entry point. It does not connect to PostgreSQL, call OpenAI, accept repository URLs or API keys, or expose repair and review routes. The adapter results in `training/` are research artifacts; the public page does not serve live adapter inference.

## Verify locally

From the repository root:

```bash
docker build -f Dockerfile.demo -t aetherforge-demo .
docker run --rm -p 127.0.0.1:10000:10000 aetherforge-demo
```

Open `http://127.0.0.1:10000/`. Both cases should show four recruited agents, findings with approved citations, contradictions or open questions, and an audit trail. `GET /health` should return `{"status":"ok"}`; `GET /api/v1/runs` should return 404. The image contains only the code and data needed for this showcase.

CI builds the image as `aetherforge-demo:local` and runs `evaluation/smoke_public_demo.py` against an ephemeral container, checking the real HTTP routes without database or model secrets.

## Earlier optional Render route

The selected hosted controlled-demo plan is now [Vercel + Neon + GitHub Actions](ZERO_UPFRONT_DEPLOYMENT.md). The Render blueprint remains an optional way to host only the read-only fictional risk showcase; it is not the selected deployment path.

`render.yaml` defines one free Docker web service with `Dockerfile.demo` and `/health` as its health check. In Render, create a **Blueprint** from the public GitHub repository and review the proposed service before applying it. The service receives a Render-hosted HTTPS URL; no VPS, custom domain, database, or model key is needed. After deployment, check `/`, both fictional cases, and `/health` at the assigned URL. Do not call the demo live until those public checks pass.

Free web services can sleep when idle, so the first visit after inactivity may take longer. This is a portfolio demonstration, not a production repair service. The full controlled repair stack remains separately runnable with Docker Compose. General repair of visitor-supplied repositories and a safe self-hosted onboarding flow still need implementation before anyone can use AetherForge on their own repository.

References: [Render Blueprints](https://render.com/docs/blueprints), [Render Docker services](https://render.com/docs/docker), and [Render free plan limits](https://render.com/docs/free).
