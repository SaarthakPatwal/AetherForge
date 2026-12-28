# The fine-tuned risk router

This folder trains and measures a small model with one job: **read a fictional risk signal and its records, and name the specialists the case needs** (incident, policy, control, third-party). The AetherForge worker can use it when it assembles a risk swarm.

The adapter only proposes. The coordinator checks the answer, the registry decides which agents can run, and keyword rules take over if the adapter is offline or gives an invalid answer.

## Why this task

Choosing a team from plain text is a real decision in the product, and it can be measured against the keyword rules already in use. An earlier adapter in this project was given the scenario's label in its input, so it learned a lookup table. That adapter and its reports were removed.

## Results

| Held-out set | System | Exact team | F1 | Valid answers |
| --- | --- | ---: | ---: | ---: |
| Test, 120 cases | Keyword rules | 7% | 0.22 | 100% |
| | Base model | 5% | 0.31 | 93% |
| | **Fine-tuned adapter** | **61%** | **0.88** | **100%** |
| Handwritten challenge, 24 cases | Keyword rules | 13% | 0.31 | 100% |
| | Base model | 8% | 0.16 | 46% |
| | **Fine-tuned adapter** | **67%** | **0.82** | **100%** |

*Exact team* means every needed specialist and no other. *F1* gives credit for partly correct teams. The adapter is far better than both alternatives and still gets the exact team wrong in about a third of cases. On the challenge set it missed 9 needed specialists and added 4 unneeded ones.

Validation by epoch: F1 0.83, 0.92, and 0.93, so epoch 3 was selected. Training took 209 seconds on an RTX 4060 Laptop GPU. Predictions and reports are in `reports/`.

## Data

| Split | Cases | Source |
| --- | ---: | --- |
| Train | 960 | Generated from sentence templates |
| Validation | 80 | Different templates and business areas |
| Test | 120 | Different templates and business areas again |
| Challenge | 24 | Written by hand before the adapter was trained |

No template or business area appears in two splits, so memorized wording cannot raise a test score. Many cases mention a subject only to rule it out ("the supplier reported no problems"), which keyword matching gets wrong. `data/manifest.json` stores the hash of each generated split, and the benchmark refuses changed data.

**Everything is fictional and written by one project**, including the challenge set. The results do not show performance on real risk events.

## Method

- Base: Qwen2.5-0.5B-Instruct (Apache-2.0) at a pinned revision.
- LoRA: rank 16, alpha 32, on the four attention projections; learning rate 2e-4; effective batch 8; seed 42.
- Only the answer tokens are trained.
- Three epochs were run and **validation chose the epoch**. Test and challenge were scored once, afterwards.
- Base and adapter get the same prompt and the same output budget. An answer that does not match the schema scores zero.
- An earlier, smaller attempt (480 rows, rank 8) was replaced after its validation results, before the test or challenge set was opened.

## Reproduce

You need an NVIDIA GPU with about 4 GB free and a separate Python 3.13 environment. Run everything from the repository root.

```powershell
uv venv training/.venv --python 3.13
```

```powershell
uv pip install --python training/.venv/Scripts/python.exe torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
```

```powershell
uv pip install --python training/.venv/Scripts/python.exe -r training/requirements.txt
```

```powershell
$env:PYTHONPATH = ".;packages/aetherforge_core/src"
```

```powershell
training/.venv/Scripts/python.exe -m training.download_model
```

```powershell
training/.venv/Scripts/python.exe -m training.prepare
```

```powershell
training/.venv/Scripts/python.exe -m training.train_adapter --epochs 3 --output-dir training/outputs/routing
```

Score each checkpoint on validation, then package the best one:

```powershell
training/.venv/Scripts/python.exe -m training.generate_predictions --split validation --adapter-dir training/outputs/routing/checkpoint-360 --output-dir training/outputs/validation
```

```powershell
training/.venv/Scripts/python.exe -m training.benchmark --split validation --adapter training/outputs/validation/adapter_validation_predictions.jsonl
```

```powershell
training/.venv/Scripts/python.exe -m training.package_adapter --source training/outputs/routing/checkpoint-360
```

## Use it in the application

```powershell
training/.venv/Scripts/python.exe -m training.serve_router
```

Set `AETHERFORGE_ROUTER_URL=http://127.0.0.1:8011` in `.env` and restart the worker. The audit trail then names the adapter in each routing decision.
