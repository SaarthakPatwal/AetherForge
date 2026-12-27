"""Train one small LoRA adapter on the synthetic routing training split only."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import peft
import torch
import transformers
from peft import LoraConfig, get_peft_model
from torch.utils.data import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments

from training.model_spec import MODEL_ID, MODEL_PATH, MODEL_REVISION


def _sha256_file(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class RoutingDataset(Dataset):
    def __init__(self, path: Path, tokenizer, max_length: int = 768) -> None:
        self.rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            messages = json.loads(line)["messages"]
            prefix = tokenizer.apply_chat_template(
                messages[:2], tokenize=True, add_generation_prompt=True
            )
            full = tokenizer.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=False
            )
            if full[: len(prefix)] != prefix or len(full) > max_length:
                raise ValueError("A training example exceeded its token budget or prompt boundary.")
            input_ids = full + [tokenizer.pad_token_id] * (max_length - len(full))
            labels = [-100] * len(prefix) + full[len(prefix) :] + [-100] * (max_length - len(full))
            attention_mask = [1] * len(full) + [0] * (max_length - len(full))
            self.rows.append(
                {
                    "input_ids": torch.tensor(input_ids, dtype=torch.long),
                    "labels": torch.tensor(labels, dtype=torch.long),
                    "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
                }
            )

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int):
        return self.rows[index]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("training/data"))
    parser.add_argument("--output-dir", type=Path, default=Path("training/outputs/adapter"))
    parser.add_argument("--max-steps", type=int, default=24)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError("This bounded training run requires a CUDA GPU.")
    if args.max_steps < 1 or args.max_steps > 100:
        raise ValueError("max-steps must be between 1 and 100.")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, local_files_only=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    dataset = RoutingDataset(args.data_dir / "train.jsonl", tokenizer)
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_PATH, local_files_only=True, dtype=torch.float16
    )
    model.config.use_cache = False
    model = get_peft_model(
        model,
        LoraConfig(
            r=8,
            lora_alpha=16,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "v_proj"],
        ),
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        max_steps=args.max_steps,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        learning_rate=2e-4,
        fp16=True,
        gradient_checkpointing=False,
        logging_steps=2,
        save_strategy="no",
        report_to=[],
        dataloader_pin_memory=False,
        remove_unused_columns=False,
        seed=42,
    )
    started = time.monotonic()
    trainer = Trainer(model=model, args=training_args, train_dataset=dataset)
    result = trainer.train()
    model.save_pretrained(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)
    config_path = args.output_dir / "adapter_config.json"
    adapter_config = json.loads(config_path.read_text(encoding="utf-8"))
    adapter_config["base_model_name_or_path"] = MODEL_ID
    adapter_config["revision"] = MODEL_REVISION
    config_path.write_text(json.dumps(adapter_config, indent=2) + "\n", encoding="utf-8")
    data_manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    report = {
        "scope": "synthetic_risk_routing_lora_proof_of_concept",
        "base_model": MODEL_ID,
        "base_revision": MODEL_REVISION,
        "train_sha256": data_manifest["splits"]["train"]["sha256"],
        "validation_sha256": data_manifest["splits"]["validation"]["sha256"],
        "test_sha256": data_manifest["splits"]["test"]["sha256"],
        "steps": args.max_steps,
        "train_loss": result.training_loss,
        "seconds": round(time.monotonic() - started, 2),
        "gpu": torch.cuda.get_device_name(0),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "peft": peft.__version__,
        "base_weights_sha256": _sha256_file(MODEL_PATH / "model.safetensors"),
        "adapter_weights_sha256": _sha256_file(args.output_dir / "adapter_model.safetensors"),
        "limitations": "Tiny templated synthetic data; held-out model evaluation is required.",
    }
    (args.output_dir / "run_manifest.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
