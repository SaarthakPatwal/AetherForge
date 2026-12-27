# Synthetic adapter experiment

This is a narrow supervised-learning experiment for **risk capability selection and approved-evidence routing**. It does not train a general repair agent or produce real risk advice. The 48 fictional examples are written by this project and generated with `training/prepare.py`: 32 training, 8 validation, and 8 held-out test rows. Whole case families stay in one split. `training/data/manifest.json` records the rows, families, and SHA-256 of each split.

From the repository root, regenerate the checked-in data with:

```powershell
$env:PYTHONPATH = ".;packages/aetherforge_core/src"
uv run python -m training.prepare --output-dir training/data
```

Each JSONL row contains a system instruction, a synthetic case, and a JSON target with four capabilities, approved evidence IDs, and the review status. The generator rejects duplicate IDs, family leakage, invalid capability labels, incorrect statuses, and targets citing unapproved evidence. These templated examples test the training pipeline; their small size and similar wording make them unsuitable as evidence of real-world model performance.

`training/benchmark.py` accepts one prediction per held-out ID, checks the split hash, and reports schema validity, team match, citation match, authorized citations, status match, and fully correct rows separately. Base and adapter predictions must use the same `test.jsonl` and inference budget. A prediction file is JSONL with `{"id":"ledger-sync-0","output":"{...model JSON...}"}` per row. Run:

```powershell
python -m training.benchmark --split test --predictions training/outputs/base_predictions.jsonl --output training/outputs/base_report.json
python -m training.benchmark --split test --predictions training/outputs/adapter_predictions.jsonl --output training/outputs/adapter_report.json
```

The local experiment used [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) at revision `7ae557604adf67be50417f59c2c2f167def9a775` (Apache 2.0 model license). It used a separate Python 3.13 environment, CUDA PyTorch 2.9.1, Transformers 4.57.6, PEFT 0.22.0, and an RTX 4060 Laptop GPU. The project application still uses Python 3.14. The selected adapter trained for 80 optimizer steps; the earlier 24-step trial was selected against on validation only. Model weights, local dependencies, and intermediate predictions stay ignored under `training/.model/`, `training/.venv/`, and `training/outputs/`.

| Held-out synthetic test, 8 cases | Base | 80-step adapter |
| --- | ---: | ---: |
| Schema-valid output | 0/8 | 8/8 |
| Correct four-agent team | 0/8 | 8/8 |
| Exact approved citations | 0/8 | 8/8 |
| Fully correct | 0/8 | 8/8 |

The versioned [adapter](artifacts/routing_lora/), [predictions and reports](reports/), and split hashes support reproduction. The packaged adapter weighs about 2.2 MB and requires the separate pinned base model. Its packaged validation output matched the original checkpoint. **Limitations:** The task and data are tiny and templated. The 80-step adapter cited unapproved evidence in 1 of 8 validation cases, despite its held-out test score. The base model's malformed outputs count as failures, not as observed unsafe citations. No real enterprise risk performance, generalization, or production safety is established. The application must enforce evidence authorization regardless of model output.

To reproduce the local experiment on a CUDA-capable Windows machine from the repository root:

```powershell
uv venv training/.venv --python 3.13
uv pip install --python training/.venv/Scripts/python.exe torch==2.9.1 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python training/.venv/Scripts/python.exe -r training/requirements.txt
training/.venv/Scripts/python.exe -m training.download_model
training/.venv/Scripts/python.exe -m training.train_adapter --max-steps 80 --output-dir training/outputs/adapter_80
training/.venv/Scripts/python.exe -m training.generate_predictions --split test --mode base --output training/outputs/base_test.jsonl
training/.venv/Scripts/python.exe -m training.generate_predictions --split test --mode adapter --adapter-dir training/outputs/adapter_80 --output training/outputs/adapter_test.jsonl
$env:PYTHONPATH = ".;packages/aetherforge_core/src"
uv run python -m training.benchmark --split test --predictions training/outputs/base_test.jsonl
uv run python -m training.benchmark --split test --predictions training/outputs/adapter_test.jsonl
```

Use the validation split for selection and run the test comparison once. Training an adapter does not grant it authority to recruit agents or access evidence; the deterministic coordinator remains the control boundary.
