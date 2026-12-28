# Risk specialist router (LoRA adapter)

Reads a fictional risk signal with its records and names the specialists it needs. It contains adapter weights only and requires [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) (Apache-2.0) at the revision in `adapter_config.json`.

`run_manifest.json` records the data hash, settings, library versions, and weight hashes. Results, method, and limits are in the [training guide](../../README.md).

Use it only to propose specialists. It must not decide which evidence, tools, or agents are allowed, and it has not been tested on real risk events.
