# Public portfolio demo

The public AetherForge showcase runs only the **fictional, read-only risk investigation**. It serves the existing browser page and synthetic case API with a dedicated `public_demo.py` entry point. It does not connect to PostgreSQL, call a model, accept repository URLs or API keys, or expose repair and review routes. The adapter results in `training/` are research artifacts; the public page does not serve live adapter inference.

## Verify locally

From the repository root:

```bash
docker build -f Dockerfile.demo -t aetherforge-demo .
docker run --rm -p 127.0.0.1:10000:10000 aetherforge-demo
```

Open `http://127.0.0.1:10000/`. All three cases should show their recruited agents, findings with approved citations, contradictions or open questions, and an audit trail. `GET /health` should return `{"status":"ok"}`; `GET /api/v1/runs` should return 404. The image contains only the code and data needed for this showcase.

CI builds the image as `aetherforge-demo:local` and runs `evaluation/smoke_public_demo.py` against an ephemeral container, checking the real HTTP routes without database or model secrets.

The showcase uses the same swarm engine as the main application, with rule-based agents and an in-memory audit trail. It has not been published. Any Docker host can run the image; it needs no secrets.
