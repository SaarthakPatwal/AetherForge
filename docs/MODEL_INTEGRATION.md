# OpenAI planner integration

The worker supports `fake` (default) and `openai` planning. The OpenAI adapter uses the official SDK and Responses Structured Outputs. It sends the objective and planning instructions, then validates three task descriptions. The server assigns IDs, capabilities, and the inspection → repair → review dependencies. The model cannot select commands or change permissions.

This integration generates plans. General LLM patch generation, independent LLM review, and fine-tuning are not implemented by this adapter. The existing pagination repair remains deterministic.

## Local configuration

Put the following in the ignored local `.env`, using your own key and a model available to your API account that supports Responses Structured Outputs:

```dotenv
AETHERFORGE_PLANNER_PROVIDER=openai
AETHERFORGE_PLANNER_MODEL=your-supported-model-id
OPENAI_API_KEY=your-local-api-key
```

Never commit `.env` or paste its contents into the project log. `OPENAI_API_KEY` is stored as a Pydantic secret and excluded from the settings representation. The fake provider remains the default. Selecting OpenAI without the required key/model fails explicitly; it does not fall back to fake results.

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = "apps/api/src;packages/aetherforge_core/src"
uv run python -m aetherforge_api.worker --once
```

This processes one queued run, if one exists. Follow the existing repository/agent seeding setup before submitting a run. Enabling this provider sends each queued run's objective to OpenAI and incurs API usage. The request uses `store=False`, a 2,500 output-token cap, a 30-second SDK timeout, and no automatic retries. The existing worker duration budget is cooperative, so it cannot forcibly interrupt an in-flight provider request.

## Verification boundary

The SDK integration is tested with an in-memory HTTP transport: valid structured responses, refusals, incomplete output, invalid schema, rate-limit errors, and timeouts. A live provider call has not been run because no API key is configured locally. Model/account access and live output quality therefore remain unverified.

Implementation references: [OpenAI quickstart](https://developers.openai.com/api/docs/quickstart) and [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
