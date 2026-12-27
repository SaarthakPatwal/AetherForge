"""Download the pinned public base model directly to an ignored local folder."""

from huggingface_hub import snapshot_download

from training.model_spec import MODEL_ID, MODEL_PATH, MODEL_REVISION


def main() -> None:
    path = snapshot_download(
        MODEL_ID,
        revision=MODEL_REVISION,
        local_dir=MODEL_PATH,
        allow_patterns=[
            "config.json",
            "generation_config.json",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
            "merges.txt",
            "model.safetensors",
        ],
        max_workers=4,
    )
    print(f"Downloaded {MODEL_ID}@{MODEL_REVISION} to {path}")


if __name__ == "__main__":
    main()
