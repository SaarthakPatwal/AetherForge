# Evaluation

This page reports what was measured, how, and what it does not show. All cases are small and were written for this project.

## Repair with a local model

`llama3.1:8b` in Ollama diagnosed each bug, wrote the patch, and reviewed it. The checks ran in the real Docker sandbox. Recorded reference fixes were not available to it.

| Set | Runs | Verified | Report |
| --- | ---: | ---: | --- |
| Held-out bugs, never used during development | 6 | **6** | `evaluation/repair_heldout_report.json` |
| Development cases, three wordings each | 12 | **9** | `evaluation/repair_agent_report.json` |

Four of the six held-out bugs were fixed on the first attempt; the others needed two and three. Runs took 10 to 33 seconds. All three failures ended in `needs_investigation` with the failing output attached. None was reported as fixed.

**How to read this**

- Every bug is in one short function, and all were written by this project. The results do not show how well it repairs a real codebase.
- Each run was done once, so the numbers are not precise rates.
- Wording matters. With the objective "never goes above the configured cap", the model fixes the cap and misses the second fault in the same function.
- The development cases guided the design. The first run solved 2 of 4. After changes to prompts and retries it solved 4 of 4, but a wider check with three wordings solved only 7 of 12. The reason was that retries repeated the same answer. Retries now vary, which gave 9 of 12. The held-out bugs were written after that change and run once.
- After a failed attempt, the author sees the output of the checks, so later attempts are not blind.

Reproduce it with Docker and Ollama running. Set `AETHERFORGE_MODEL_PROVIDER` and `AETHERFORGE_MODEL_NAME` first, and `PYTHONPATH` as in the [setup guide](DEPLOYMENT.md):

```powershell
uv run python -m evaluation.run_repair_agents --heldout
```

```powershell
uv run python -m evaluation.run_repair_agents
```

## Hosted model: Groq

On 28 December 2026, `openai/gpt-oss-20b` on Groq's free plan fixed all six held-out bugs on the first patch (`evaluation/repair_heldout_groq_report.json`), in 4 to 22 seconds each, including rate-limit waits. In one of them the diagnosis answer was unusable and the rule-based backup took that step. One risk case (supplier-linked payment delays) completed with all seven model calls accepted.

An earlier live run exposed two checks that were too strict for this model, a diagnosis citing one line past the end of the file and a residual risk answered as "None". Both were fixed before the held-out run. The six bugs are small and each was run once, so this does not show that either model is better.

```powershell
uv run python -m evaluation.run_repair_agents --heldout --output evaluation/repair_heldout_groq_report.json
```

## Recorded fixes

`evaluation.run_baseline` replays the two recorded fixes (pagination and parser) in the sandbox. For both, the original failed and the fixed version passed. This checks the sandbox, not a model.

## Risk swarm

The behaviour is checked by tests: which team each case recruits, replacement after a failure, refusal of unapproved citations, detection of contradictions, and escalation. **The quality of the model's written insight has not been scored.** A person must judge it.

## Fine-tuned router

| Held-out set | System | Exact team | F1 | Valid answers |
| --- | --- | ---: | ---: | ---: |
| Test, 120 cases | Keyword rules | 7% | 0.22 | 100% |
| | Base model | 5% | 0.31 | 93% |
| | **Fine-tuned adapter** | **61%** | **0.88** | **100%** |
| Handwritten challenge, 24 cases | Keyword rules | 13% | 0.31 | 100% |
| | Base model | 8% | 0.16 | 46% |
| | **Fine-tuned adapter** | **67%** | **0.82** | **100%** |

*Exact team* means every needed specialist and no other. *F1* gives credit for partly correct teams. The adapter is far better than both alternatives and still gets the exact team wrong in about a third of cases. On the challenge set it missed 9 needed specialists and added 4 unneeded ones.

[Training](../training/README.md) explains the data, the method, and the limits.

## What would make this stronger

- Repair cases written by other people and never used while developing, with several runs per case.
- A comparison of the swarm with a single agent on the same budget.
- Routing cases labelled by people who know risk work.
