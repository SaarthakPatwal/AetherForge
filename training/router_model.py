"""Load the pinned base model, with or without the adapter, and answer routing prompts."""

from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from training.model_spec import MODEL_PATH
from training.routing_task import INSTRUCTION, render_case

ADAPTER_PATH = Path("training/artifacts/routing_lora")
_MAX_INPUT_TOKENS = 1024


class RouterModel:
    """Greedy, short, deterministic generation for one routing task."""

    def __init__(self, adapter: Path | None) -> None:
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if self.device != "cpu" else torch.float32
        self._tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, local_files_only=True)
        model = AutoModelForCausalLM.from_pretrained(
            MODEL_PATH, local_files_only=True, dtype=dtype
        ).to(self.device)
        self._model = PeftModel.from_pretrained(model, adapter) if adapter else model
        self._model.eval()

    def answer(self, signal: str, records: list[str]) -> str:
        messages = [
            {"role": "system", "content": INSTRUCTION},
            {"role": "user", "content": render_case(signal, records)},
        ]
        prompt = self._tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, return_tensors="pt"
        ).to(self.device)
        if prompt.shape[-1] > _MAX_INPUT_TOKENS:
            raise ValueError("The case is too long for the router.")
        with torch.inference_mode():
            generated = self._model.generate(
                prompt,
                attention_mask=torch.ones_like(prompt),
                max_new_tokens=60,
                do_sample=False,
                temperature=None,
                top_p=None,
                top_k=None,
                pad_token_id=self._tokenizer.eos_token_id,
            )
        text = self._tokenizer.decode(generated[0][prompt.shape[-1] :], skip_special_tokens=True)
        return text.strip()
