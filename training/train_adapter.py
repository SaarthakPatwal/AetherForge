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
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    Trainer,
    TrainingArguments,
    set_seed,
)

from training.model_spec import MODEL_ID, MODEL_PATH, MODEL_REVISION

GPU_MEMORY_LIMIT = 3 * 2**30


def _sha256_file(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class RoutingDataset(Dataset):
    def __init__(self, path: Path, tokenizer, max_length: int = 512) -> None:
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
            # Only the answer is scored; the padding collator masks added tokens with -100.
            self.rows.append(
                {
                    "input_ids": full,
                    "labels": [-100] * len(prefix) + full[len(prefix) :],
                    "attention_mask": [1] * len(full),
                }
            )

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int):
        return self.rows[index]


class AnswerTrainer(Trainer):
    """Compute vocabulary scores for the answer only; the loss is unchanged.

    Scoring every prompt token against 151,000 words needs several extra gigabytes.
    """

    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
        labels = inputs["labels"]
        scored = labels != -100
        first = int(scored.any(dim=0).nonzero()[0])
        # The token before the answer predicts the answer's first token.
        outputs = model(
            input_ids=inputs["input_ids"],
            attention_mask=inputs["attention_mask"],
            logits_to_keep=labels.shape[1] - first + 1,
        )
        total = torch.nn.functional.cross_entropy(
            outputs.logits[:, :-1].float().flatten(0, 1),
            labels[:, first:].flatten(),
            ignore_index=-100,
            reduction="sum",
        )
        loss = total / (scored.sum() if num_items_in_batch is None else num_items_in_batch)
        return (loss, outputs) if return_outputs else loss


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("training/data"))
    parser.add_argument("--output-dir", type=Path, default=Path("training/outputs/adapter"))
    parser.add_argument("--epochs", type=int, default=3)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError("This bounded training run requires a CUDA GPU.")
    if not 1 <= args.epochs <= 5:
        raise ValueError("epochs must be between 1 and 5.")
    # Windows counts cached GPU memory as system memory, so cap the cache and reuse it.
    total_memory = torch.cuda.get_device_properties(0).total_memory
    torch.cuda.set_per_process_memory_fraction(min(1.0, GPU_MEMORY_LIMIT / total_memory))
    set_seed(42)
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
            r=16,
            lora_alpha=32,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        ),
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        # Four small batches per update: the same effective batch of 8 with less memory.
        per_device_train_batch_size=2,
        gradient_accumulation_steps=4,
        learning_rate=2e-4,
        fp16=True,
        gradient_checkpointing=False,
        logging_steps=20,
        # Every epoch is kept so that validation, not the test split, picks one.
        save_strategy="epoch",
        save_only_model=True,
        report_to=[],
        dataloader_pin_memory=False,
        remove_unused_columns=False,
        seed=42,
    )
    started = time.monotonic()
    collator = DataCollatorForSeq2Seq(tokenizer, label_pad_token_id=-100, pad_to_multiple_of=64)
    trainer = AnswerTrainer(
        model=model, args=training_args, train_dataset=dataset, data_collator=collator
    )
    result = trainer.train()
    data_manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    steps_per_epoch = trainer.state.global_step // args.epochs
    report = {
        "scope": data_manifest["task"],
        "base_model": MODEL_ID,
        "base_revision": MODEL_REVISION,
        "train_sha256": data_manifest["splits"]["train"]["sha256"],
        "epochs_run": args.epochs,
        "train_rows": len(dataset),
        "final_train_loss": round(result.training_loss, 4),
        "seconds": round(time.monotonic() - started, 2),
        "seed": 42,
        "gpu": torch.cuda.get_device_name(0),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "peft": peft.__version__,
        "base_weights_sha256": _sha256_file(MODEL_PATH / "model.safetensors"),
        "limitations": "Fictional template-based text written by one project.",
    }
    for epoch in range(1, args.epochs + 1):
        checkpoint = args.output_dir / f"checkpoint-{steps_per_epoch * epoch}"
        manifest = {
            **report,
            "selected_epoch": epoch,
            "adapter_weights_sha256": _sha256_file(checkpoint / "adapter_model.safetensors"),
        }
        (checkpoint / "run_manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps(report, indent=2))
    print(f"Peak GPU cache: {torch.cuda.max_memory_reserved() / 2**20:.0f} MiB")


if __name__ == "__main__":
    main()
