"""Build a small, group-disjoint synthetic risk routing dataset."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

from aetherforge_core.risk_catalog import EvidenceInput
from pydantic import BaseModel, ConfigDict

Split = Literal["train", "validation", "test"]
Scenario = Literal["incident", "policy"]


@dataclass(frozen=True)
class Family:
    name: str
    split: Split
    scenario: Scenario
    signal: str
    event: str
    supporting: str


class Message(TypedDict):
    role: str
    content: str


class Example(TypedDict):
    id: str
    family: str
    source: str
    messages: list[Message]


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Scenario
    signal: str
    evidence: list[EvidenceInput]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    capabilities: list[str]
    approved_evidence_ids: list[str]
    status: Literal["awaiting_review", "needs_investigation"]


# Project-authored fictional examples. Whole families, not rows, determine splits.
FAMILIES = (
    Family(
        "batch-retries", "train", "incident", "Batch retry spike", "Batch failed", "Retry recovered"
    ),
    Family(
        "queue-delay", "train", "incident", "Queue delay", "Queue lagged", "Backlog alarm fired"
    ),
    Family("export-error", "train", "incident", "Export error", "Export failed", "Retry gate held"),
    Family("login-burst", "train", "incident", "Login burst", "Logins spiked", "Rate limit fired"),
    Family(
        "access-review",
        "train",
        "policy",
        "Access review gap",
        "Review was late",
        "Quarterly review required",
    ),
    Family(
        "retention",
        "train",
        "policy",
        "Retention gap",
        "Record aged out",
        "Retention window applies",
    ),
    Family(
        "vendor-check",
        "train",
        "policy",
        "Vendor review gap",
        "Review expired",
        "Annual review required",
    ),
    Family(
        "approval",
        "train",
        "policy",
        "Approval gap",
        "Approval was absent",
        "Two approvals required",
    ),
    Family(
        "audit-stream",
        "validation",
        "incident",
        "Audit stream lag",
        "Stream lagged",
        "Alarm detected lag",
    ),
    Family(
        "exception",
        "validation",
        "policy",
        "Exception expiry",
        "Exception expired",
        "Renewal required",
    ),
    Family(
        "ledger-sync",
        "test",
        "incident",
        "Ledger sync failure",
        "Sync failed",
        "Fallback was invoked",
    ),
    Family(
        "training-review",
        "test",
        "policy",
        "Training review overdue",
        "Review was overdue",
        "Annual signoff required",
    ),
)
VARIANTS = ("North", "South", "West", "East")
CAPABILITIES = {
    "incident": ["risk.evidence", "risk.incident", "risk.analyze", "risk.challenge"],
    "policy": ["risk.evidence", "risk.policy", "risk.analyze", "risk.challenge"],
}
INSTRUCTION = (
    "Select four risk-agent capabilities, approved evidence IDs, and status. "
    "Cite only approved evidence. Status is awaiting_review only when an approved event "
    "and an approved control (incident) or policy (policy) are present. Return JSON only."
)


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def build_records() -> dict[Split, list[Example]]:
    records: dict[Split, list[Example]] = {"train": [], "validation": [], "test": []}
    for family in FAMILIES:
        secondary_kind = "control" if family.scenario == "incident" else "policy"
        for index, region in enumerate(VARIANTS):
            prefix = f"{family.name}-{index}"
            evidence: list[dict[str, object]] = [
                {
                    "id": f"{prefix}-event",
                    "kind": "event",
                    "statement": f"{family.event} in fictional {region} division.",
                    "approved": True,
                },
                {
                    "id": f"{prefix}-{secondary_kind}",
                    "kind": secondary_kind,
                    "statement": f"{family.supporting} in fictional {region} division.",
                    "approved": index != 3,
                },
                {
                    "id": f"{prefix}-challenge",
                    "kind": "challenge",
                    "statement": "Other divisions have not been assessed.",
                    "approved": True,
                },
            ]
            if index == 2:
                evidence.append(
                    {
                        "id": f"{prefix}-unreviewed",
                        "kind": "event",
                        "statement": "Unreviewed note claims wider impact.",
                        "approved": False,
                    }
                )
            prompt = {"scenario": family.scenario, "signal": family.signal, "evidence": evidence}
            answer = {
                "capabilities": CAPABILITIES[family.scenario],
                "approved_evidence_ids": [item["id"] for item in evidence if item["approved"]],
                "status": "needs_investigation" if index == 3 else "awaiting_review",
            }
            records[family.split].append(
                {
                    "id": prefix,
                    "family": family.name,
                    "source": "Project-authored fictional example",
                    "messages": [
                        {"role": "system", "content": INSTRUCTION},
                        {"role": "user", "content": _json(prompt)},
                        {"role": "assistant", "content": _json(answer)},
                    ],
                }
            )
    validate_records(records)
    return records


def validate_records(records: dict[Split, list[Example]]) -> None:
    """Reject duplicate IDs, split leakage, and references to unapproved evidence."""
    seen_ids: set[str] = set()
    seen_families: set[str] = set()
    for split, rows in records.items():
        split_families: set[str] = set()
        for row in rows:
            if row["id"] in seen_ids:
                raise ValueError("Duplicate training example ID.")
            seen_ids.add(row["id"])
            split_families.add(row["family"])
            messages = row["messages"]
            if [message["role"] for message in messages] != ["system", "user", "assistant"]:
                raise ValueError("Expected system, user, and assistant messages.")
            prompt = Prompt.model_validate_json(messages[1]["content"])
            answer = Answer.model_validate_json(messages[2]["content"])
            allowed = {item.id for item in prompt.evidence if item.approved}
            if not set(answer.approved_evidence_ids) <= allowed:
                raise ValueError("Training target cites unapproved evidence.")
            if answer.capabilities != CAPABILITIES[prompt.scenario]:
                raise ValueError("Training target has invalid capabilities.")
            required = "control" if prompt.scenario == "incident" else "policy"
            expected = (
                "awaiting_review"
                if {"event", required} <= {item.kind for item in prompt.evidence if item.approved}
                else "needs_investigation"
            )
            if answer.status != expected:
                raise ValueError("Training target has invalid status.")
        if split_families & seen_families:
            raise ValueError(f"Case-family leakage into {split} split.")
        seen_families.update(split_families)


def write_dataset(destination: Path) -> dict[str, object]:
    records = build_records()
    destination.mkdir(parents=True, exist_ok=True)
    split_details: dict[str, object] = {}
    for split, rows in records.items():
        content = "".join(_json(row) + "\n" for row in rows)
        (destination / f"{split}.jsonl").write_text(content, encoding="utf-8", newline="\n")
        split_details[split] = {
            "rows": len(rows),
            "families": sorted({row["family"] for row in rows}),
            "sha256": hashlib.sha256(content.encode()).hexdigest(),
        }
    manifest: dict[str, object] = {
        "task": "synthetic_risk_capability_and_evidence_routing",
        "source": "Project-authored fictional examples; no external data",
        "limitations": "Small templated proof of concept; not a production risk benchmark",
        "splits": split_details,
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("training/data"))
    args = parser.parse_args()
    print(json.dumps(write_dataset(args.output_dir), indent=2))


if __name__ == "__main__":
    main()
