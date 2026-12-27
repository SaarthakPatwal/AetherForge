"""Copy a measured LoRA checkpoint into a portable, versioned artifact."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from training.model_spec import MODEL_ID, MODEL_PATH, MODEL_REVISION


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def package(source: Path, destination: Path) -> dict[str, object]:
    run = json.loads((source / "run_manifest.json").read_text(encoding="utf-8"))
    if run["base_model"] != MODEL_ID or run["base_revision"] != MODEL_REVISION:
        raise ValueError("Adapter was trained from a different base model revision.")
    destination.mkdir(parents=True, exist_ok=True)
    weights = destination / "adapter_model.safetensors"
    shutil.copyfile(source / "adapter_model.safetensors", weights)
    config = json.loads((source / "adapter_config.json").read_text(encoding="utf-8"))
    config["base_model_name_or_path"] = MODEL_ID
    config["revision"] = MODEL_REVISION
    (destination / "adapter_config.json").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    manifest = {
        **run,
        "base_weights_sha256": digest(MODEL_PATH / "model.safetensors"),
        "adapter_weights_sha256": digest(weights),
        "artifact_notes": "Adapter weights only; obtain the pinned base model separately.",
    }
    (destination / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("training/outputs/adapter_80"))
    parser.add_argument("--destination", type=Path, default=Path("training/artifacts/routing_lora"))
    args = parser.parse_args()
    print(json.dumps(package(args.source, args.destination), indent=2))


if __name__ == "__main__":
    main()
