# Evaluation

This page reports what was measured, how, and what it does not show. The repair and routing cases are small and were written for this project. The repository questions use real bug reports.

## Repository questions: does a team beat one agent?

Nine real bug reports from [SWE-bench Lite](https://www.swebench.com) (six from `psf/requests`, three from `pallets/flask`). Each method gets the issue text and the code as it was when the bug was reported, and names up to three files. It scores if a file the real fix changed is among them. Model: `llama3.1:8b`, run on 29 December 2026.

| Method | Right file first | Right file in its three | Model calls per bug | Tokens per bug | Seconds per bug |
| --- | ---: | ---: | ---: | ---: | ---: |
| Keyword search, no AI | 2 of 9 | 5 of 9 | 0 | 0 | under 1 |
| One agent | **5 of 9** | 6 of 9 | 6.6 | 9,301 | 13 |
| Swarm | 4 of 9 | 6 of 9 | 17.2 | 33,363 | 71 |

**With this model the swarm is not better than one agent.** It finds the right file about as often and costs about three and a half times as many tokens. Both clearly beat keyword search at naming the right file first.

**How to read this**

- Nine bugs from two projects is far too few to separate 4 from 5.
- It measures finding files, not whether the explanation or the suggested change is correct.
- The first run scored the swarm 1 first and 5 in three (one agent: 5 and 6). Two of its answers were lost by a fault in how file names were read (`sessions.py:84-163` and installed paths copied from a traceback). The table is the rerun after that fix, so these nine are no longer untouched by development.
- A stronger model may change the result in either direction. It has not been measured.

To reproduce it, put the two clones and the two data files in one folder outside the project:

```powershell
git clone --no-checkout https://github.com/psf/requests.git requests
```

```powershell
git clone --no-checkout https://github.com/pallets/flask.git flask
```

```powershell
Invoke-WebRequest "https://datasets-server.huggingface.co/filter?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&where=%22repo%22%3D%27psf%2Frequests%27" -OutFile requests.json
```

```powershell
Invoke-WebRequest "https://datasets-server.huggingface.co/filter?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&where=%22repo%22%3D%27pallets%2Fflask%27" -OutFile flask.json
```

Then, with the model and `PYTHONPATH` set, and `$data` holding that folder's path:

```powershell
uv run python -m evaluation.measure_questions --rows $data\requests.json $data\flask.json --repos $data
```

Search by meaning was added after this measurement, and the investigator and challenger got stricter instructions. The table has not been rerun since.

The results are in `evaluation/question_report.json`. Nothing from the two repositories is executed.

## Does search by meaning help?

People rarely use the words the code uses. This compares search by words alone with words and meaning together (`nomic-embed-text`), on the same nine bug reports and on 24 questions in plain words about the same two projects, such as "Why do people get logged out when they close their browser?". "Agent" is the Code Searcher with `llama3.1:8b`, choosing its own searches. The numbers count how often a right file is among the first three. Run on 29 December 2026.

| Who searches | Questions | Words | Words and meaning | Gained / lost |
| --- | --- | ---: | ---: | ---: |
| Search alone | 24 in plain words | 6 | **13** | 7 / 0 |
| Search alone | 9 bug reports | 5 | 7 | 2 / 0 |
| Agent | 24 in plain words | 8 | **12** | 5 / 1 |
| Agent | 9 bug reports | 7 | 8 | 2 / 1 |

**Search by meaning helps the search itself, most on questions in plain words.** For the agent the numbers point the same way, but the difference is small enough to be chance (exact sign test over all 33: search alone p = 0.004, agent p = 0.18).

**How to read this**

- Half of the plain questions still end without a right file in the agent's three.
- The right file in *first* place barely changed: 6 to 9 of 33 for search alone, 11 to 13 for the agent.
- The 24 questions and their right files were written by the AI assistant that helped build this project. They were fixed before the first result was seen, but they are not independent.
- It measures finding files, not the quality of the final answer.
- The first question about a repository takes 13 to 20 seconds longer while its code is indexed. Later ones reuse the index.

With the same two clones and data files as above, and `AETHERFORGE_EMBEDDING_MODEL=nomic-embed-text` set:

```powershell
uv run python -m evaluation.measure_search --rows $data\requests.json $data\flask.json --repos $data --agent
```

The questions are in `evaluation/plain_questions.json`, the results in `evaluation/search_report.json`.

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

### Four questions, read by hand

On 30 December 2026 the full team answered four questions on `openai/gpt-oss-20b` (Groq, free plan) and on `llama3.1:8b`: two about `pallets/itsdangerous`, one about `pallets/flask`, one about `psf/requests`. Each explanation was compared with the source code.

| Model | Explanation correct | Time per question | Model calls per question |
| --- | --- | --- | --- |
| `gpt-oss-20b` on Groq | 4 of 4 | 1 to 2 minutes, mostly waiting for the limit | 9 to 15 |
| `llama3.1:8b` on this computer | 0 of 4; one was partly right | 30 to 60 seconds | 10 to 17 |

**This is a check, not a benchmark.** Four questions are very few, these projects are famous enough for a model to know them already, and the AI assistant that helped build this project judged the answers. The local model marked all four of its answers low confidence.

The check found two faults, fixed the same day:

- When the model replied in prose instead of calling a tool, everything that agent had read was lost. It is now kept.
- For `psf/requests` the model answered from memory. The explanation was right, but it named the wrong file and claimed high confidence without the deciding code having been read. Now the team opens any file an answer names and answers again, and confidence is low if a named file was never read. On the same question it then read `sessions.py` and cited the lines that remove the header.

The first three questions were not repeated after the second fix. The rule cannot catch an answer from memory that names a file the team happened to read.

### Repairs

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
- The swarm against one agent on many more bugs, with a stronger model.
- Routing cases labelled by people who know risk work.
