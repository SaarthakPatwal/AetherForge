"""Write greedy predictions for one split. Base and adapter use the same prompt and budget."""

import argparse
import json
from pathlib import Path

from training.benchmark import load_split
from training.router_model import RouterModel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("validation", "test", "challenge"), nargs="+")
    parser.add_argument("--adapter-dir", type=Path, help="Omit to measure the base model")
    parser.add_argument("--data-dir", type=Path, default=Path("training/data"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    model = RouterModel(args.adapter_dir)
    name = "adapter" if args.adapter_dir else "base"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for split in args.split:
        cases, _ = load_split(args.data_dir, split)
        rows = [
            {"id": case.id, "output": model.answer(case.signal, list(case.records))}
            for case in cases
        ]
        path = args.output_dir / f"{name}_{split}_predictions.jsonl"
        path.write_bytes(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
        )
        print(f"Wrote {len(rows)} predictions to {path}.")


if __name__ == "__main__":
    main()
