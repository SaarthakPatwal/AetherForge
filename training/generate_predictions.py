"""Generate comparable greedy predictions from the base model or trained adapter."""

import argparse
import json
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from training.model_spec import MODEL_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--mode", choices=("base", "adapter"), required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("training/data"))
    parser.add_argument("--adapter-dir", type=Path, default=Path("training/outputs/adapter"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError("Model comparison requires the same CUDA inference environment.")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_PATH, local_files_only=True, dtype=torch.float16, device_map="cuda:0"
    )
    if args.mode == "adapter":
        model = PeftModel.from_pretrained(model, args.adapter_dir)
    model.eval()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for line in (args.data_dir / f"{args.split}.jsonl").read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        prompt = tokenizer.apply_chat_template(
            item["messages"][:2], tokenize=True, add_generation_prompt=True, return_tensors="pt"
        ).to("cuda:0")
        with torch.inference_mode():
            generated = model.generate(
                prompt,
                attention_mask=torch.ones_like(prompt),
                max_new_tokens=160,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        output = tokenizer.decode(generated[0][prompt.shape[-1] :], skip_special_tokens=True)
        rows.append({"id": item["id"], "output": output.strip()})
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    print(f"Wrote {len(rows)} {args.mode} predictions from the {args.split} split.")


if __name__ == "__main__":
    main()
