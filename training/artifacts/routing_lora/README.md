# Synthetic risk routing LoRA adapter

This is the 80-step adapter selected on the validation split. It contains LoRA weights only. Load the separate [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) base at revision `7ae557604adf67be50417f59c2c2f167def9a775` first. The base model's card lists Apache 2.0. The source examples are project-authored and fictional.

`adapter_config.json` names the public base model and pinned revision. `run_manifest.json` records data split hashes, library versions, training duration, GPU, and base/adapter weight hashes. The measured held-out predictions and reports are in `training/reports/`.

This adapter is a narrow proof of concept for choosing risk-agent capabilities and approved evidence IDs. It must not make authorization decisions by itself. It is not a repository-repair adapter or an enterprise risk model.
