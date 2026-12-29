# Models

AetherForge uses language models in two places: agents that need judgement, and an optional fine-tuned router. It also runs with no model at all.

## Choose a provider

Set these in `.env`, then restart the API and the worker.

| `AETHERFORGE_MODEL_PROVIDER` | What runs | Needs |
| --- | --- | --- |
| `none` (default) | Rule-based agents only | Nothing |
| `ollama` | A model on this computer | [Ollama](https://ollama.com) and a downloaded model |
| `groq` | A hosted model, with a free plan | `GROQ_API_KEY`; suggested model `openai/gpt-oss-20b` |
| `openai` | A hosted model | `OPENAI_API_KEY` and a funded account |
| `openrouter` | A hosted model | `OPENROUTER_API_KEY` and a model that supports structured output |

`AETHERFORGE_MODEL_NAME` names the model, for example `llama3.1:8b`. That model has been tested here on an 8 GB GPU. The first call loads it and can take about a minute.

A Claude or ChatGPT subscription does not include API access. **Groq has been tested with a live account. OpenAI and OpenRouter have been tested only against simulated responses.**

Local models are reached through Ollama's own API. It forces each reply into the expected shape and accepts a context size, `AETHERFORGE_OLLAMA_CONTEXT` (default 8192).

## What a hosted model may see

Risk cases are fictional, so hosted models may read them. Repository source is different: with `groq`, `openai`, or `openrouter`, the repair agents that read source stay rule-based until you set `AETHERFORGE_ALLOW_SOURCE_EGRESS=true`. The audit trail records when a model was withheld. A repair objective that matches no approved case may still be sent to the hosted model for matching, so do not put confidential text in an objective.

## Limits on every call

- The input is at most 24,000 characters and the output is capped per agent.
- The answer must match a strict schema. Unknown fields and invented evidence IDs are rejected.
- Each call counts towards the run's budget and is stored with its duration and tokens. Prompts are not stored.
- Timeouts, rate limits, refusals, truncated output, and invalid JSON become one safe error, and another agent takes over.

## The fine-tuned router

A small LoRA adapter can propose which risk specialists a signal needs. Train or use the packaged adapter as described in [training](../training/README.md), then start it and point the worker at it:

```powershell
training/.venv/Scripts/python.exe -m training.serve_router
```

```powershell
$env:AETHERFORGE_ROUTER_URL = "http://127.0.0.1:8011"
```

It listens only on this computer. If it is offline or gives an invalid answer, the worker uses the keyword rules and records why.
