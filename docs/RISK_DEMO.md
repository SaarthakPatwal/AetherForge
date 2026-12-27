# Synthetic risk swarm demo

This local, deterministic demonstration uses two fictional investigations in `evaluation/risk_cases.json`: an incident signal and a policy signal. Each recruits four executable agents by capability from a five-agent registry. The teams differ by specialist (`risk.incident` or `risk.policy`). The coordinator passes typed findings between agents, checks that citations refer only to approved synthetic evidence, records a bounded audit, and returns a provisional report with contradictions, evidence gaps, and a human-review state.

Run from the repository root in PowerShell:

```powershell
$env:PYTHONPATH = "packages/aetherforge_core/src"
uv run python evaluation/run_risk_demo.py --output evaluation/risk_demo_report.json
```

The current report contains two cases, each with four recruited agents and status `awaiting_review`. The unapproved item in the incident case is excluded. Missing capabilities, essential evidence, or authorized citations lead to `needs_investigation`; tests cover these paths. `record_human_decision` finalizes and dissolves a temporary swarm without external writes.

The same bundled cases are also available through read-only FastAPI routes: `GET /api/v1/risk-demo/cases` lists them, and `GET /api/v1/risk-demo/cases/{case_id}/report` runs a fresh investigation. These routes need no database and accept no user-supplied evidence. The API image includes the versioned dataset; its build and packaged-case smoke test passed locally. They are for a local synthetic demonstration; they do not store reports or decisions.

Open `/risk-demo/` on the local API to inspect both investigations in a browser. The page shows the recruited agents, findings with citations, contradictions, evidence gaps, and audit trail. Desktop and mobile Chromium checks use real responses from the local API and passed. The page is read-only and does not offer a decision button because decisions are not persisted by this prototype.

**Limits:** This is a separate local prototype. It uses deterministic rules, makes zero model calls, and is not connected to the FastAPI run store or dashboard. It does not yet demonstrate autonomous recruitment from changing evidence, agent replacement, the supplied hackathon dataset, fine-tuning, or a production risk decision. The report is synthetic and must not be interpreted as real enterprise risk advice.
