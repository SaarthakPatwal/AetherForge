"""Build the synthetic specialist-routing dataset.

Splits share neither sentence templates nor business domains, so a test score cannot come
from memorized wording. Every example also contains records that mention a subject only to
rule it out, which a keyword match gets wrong.
"""

import argparse
import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

from training.routing_task import (
    INSTRUCTION,
    SPECIALISTS,
    Specialist,
    parse_answer,
    render_answer,
    render_case,
)

Split = Literal["train", "validation", "test"]
SEED = 20261228
COUNTS: dict[Split, int] = {"train": 960, "validation": 80, "test": 120}


@dataclass(frozen=True, slots=True)
class Pool:
    """Wording available to one split. ``{s}`` is a system, ``{t}`` a team, ``{v}`` a firm."""

    domains: tuple[tuple[str, str, str], ...]
    signals: dict[Specialist, tuple[str, ...]]
    records: dict[Specialist, tuple[str, ...]]
    ruled_out: dict[Specialist, tuple[str, ...]]
    neutral: tuple[str, ...]


class Message(TypedDict):
    role: str
    content: str


class Example(TypedDict):
    id: str
    source: str
    messages: list[Message]


POOLS: dict[Split, Pool] = {
    "train": Pool(
        domains=(
            ("statement batch", "Atlas team", "Brightwater Systems"),
            ("card settlement job", "Harbor team", "Cobalt Messaging"),
            ("customer login page", "Juniper team", "Driftwood Hosting"),
            ("fraud scoring service", "Kestrel team", "Elmgate Data"),
            ("branch scheduling tool", "Lantern team", "Fernhill Software"),
            ("mortgage document store", "Mariner team", "Greyrock Archive"),
            ("payroll export", "Nimbus team", "Hollis Payroll"),
            ("mobile deposit queue", "Orchard team", "Ironbridge Imaging"),
            ("treasury dashboard", "Pinnacle team", "Jasper Analytics"),
            ("identity directory", "Quarry team", "Kingfisher Identity"),
            ("notification sender", "Redwood team", "Larkspur Mobile"),
            ("general ledger feed", "Summit team", "Millstone Cloud"),
        ),
        signals={
            "risk.incident": (
                "The {s} stopped working for part of the morning.",
                "Users of the {s} saw errors for two hours.",
                "The {s} is running far slower than normal.",
                "The {s} crashed twice overnight.",
                "Several people could not use the {s} yesterday.",
                "The {s} lost part of its data after an update.",
                "Orders are piling up because the {s} is stuck.",
                "The {s} gave wrong balances to some account holders.",
                "A power fault took the {s} out of action.",
                "Night work on the {s} did not finish in time.",
            ),
            "risk.policy": (
                "The {t} appears to have missed a required deadline.",
                "A change to the {s} may not have had the approval it needs.",
                "The {t} is keeping records longer than the standard allows.",
                "The {t} has not signed its yearly attestation.",
                "An exception for the {s} expired without renewal.",
                "A form that the {t} had to complete was never sent.",
                "The {t} did not follow the written procedure.",
                "The {s} is being used in a way our rules do not permit.",
                "A manager in the {t} allowed something the standard forbids.",
                "The {t} let a compulsory course run out.",
            ),
            "risk.control": (
                "A safeguard on the {s} may not have worked.",
                "The daily check of the {s} did not catch a mismatch.",
                "The alert that protects the {s} stayed silent.",
                "Someone switched off a limit on the {s}.",
                "The backup process for the {s} was tested and gave odd results.",
                "The filter that guards the {s} blocked a suspicious file.",
                "Nobody was warned when the {s} went past its limit.",
                "The balance comparison for the {s} missed a gap.",
                "The protection around the {s} was turned off during work.",
                "An inspection found that a safety step on the {s} does not work.",
            ),
            "risk.thirdparty": (
                "{v} changed something that affects the {s}.",
                "The company that runs part of the {s} reported a problem.",
                "{v} may not be delivering the service agreed for the {s}.",
                "An outside contractor had access to the {s}.",
                "{v} moved our {s} data to a different site.",
                "We depend on {v} for the {s}, and {v} is in trouble.",
                "A mistake at {v} reached our {s}.",
                "Staff of {v} handled our {s} files badly.",
                "{v} was late with parts for the {s}.",
                "The firm we pay to look after the {s} let someone else do the work.",
            ),
        },
        records={
            "risk.incident": (
                "The {s} returned errors to 340 users between 09:10 and 10:45.",
                "The {s} failed three times before finishing.",
                "Response time on the {s} rose from 2 to 19 seconds.",
                "The service desk logged 27 complaints about the {s}.",
                "The {s} was unavailable for 52 minutes.",
                "Work in the {s} backed up until midday.",
                "Account holders saw a wrong balance for most of Tuesday.",
                "The {s} had to be restarted by hand.",
                "Half of the overnight items were still waiting at 08:00.",
                "Pages in the {s} took a minute to open.",
                "A disk fault stopped the {s} at 02:15.",
                "Visitors were sent home because nothing could be booked.",
                "The update corrupted 1,200 entries in the {s}.",
            ),
            "risk.policy": (
                "The standard requires two approvals, and only one is on file.",
                "The {t} review was due 18 days ago and is still open.",
                "The rule limits retention to seven years; these files are nine years old.",
                "No signed attestation from the {t} exists for this quarter.",
                "The exception ended in March and nobody renewed it.",
                "The change went ahead without the mandatory risk assessment.",
                "The procedure forbids this, and the {t} did it anyway.",
                "The form was due on Friday and has not arrived.",
                "Staff must renew the course every year; five did not.",
                "The standard allows access for 30 days, and this lasted 90.",
                "The {t} did not ask for the permission that the rules demand.",
                "The required report to the committee was never written.",
                "Files had to be destroyed last year and still exist.",
            ),
            "risk.control": (
                "The monitoring alert fired 80 minutes late.",
                "The reconciliation check passed even though the totals differed.",
                "The automatic retry recovered the {s} on the second attempt.",
                "The transfer limit was disabled for four hours.",
                "The failover test did not switch the {s} to its standby.",
                "The access block worked and stopped the request.",
                "The filter caught the file before it was opened.",
                "The totals were compared, but the gap was not seen.",
                "No warning went out when the limit was passed.",
                "The standby took over within ten seconds.",
                "The camera that watches the door had been unplugged.",
                "A second person is supposed to verify entries, and that step failed.",
                "The system rejected the payment because the limit applied.",
            ),
            "risk.thirdparty": (
                "{v} confirmed that its own platform caused the fault.",
                "{v} published a notice about a change to its gateway.",
                "The contract makes {v} responsible for the {s}.",
                "{v} uses a subcontractor that we had not been told about.",
                "{v} missed its agreed service level this month.",
                "A contractor employed by {v} made the update.",
                "{v} sent the wrong file.",
                "The fault began at {v} and spread to us.",
                "We buy this service from {v}.",
                "{v} passed the task to a small firm abroad.",
                "An engineer from {v} left the cabinet open.",
                "{v} has asked for more time to deliver.",
                "{v} says that its own staff made the mistake.",
            ),
        },
        ruled_out={
            "risk.incident": (
                "The {s} ran normally and no user was affected.",
                "No errors or delays were recorded for the {s}.",
                "Service was not interrupted at any time.",
                "Everything stayed available and quick.",
                "Account holders did not notice anything unusual.",
                "The {s} worked as it always does.",
            ),
            "risk.policy": (
                "Every required approval was in place.",
                "The policy review was finished before its deadline.",
                "No policy requirement applies to this matter.",
                "The {t} followed the written procedure in full.",
                "Permission was requested and given beforehand.",
                "All forms and courses are up to date.",
            ),
            "risk.control": (
                "Controls were not part of this matter.",
                "No alert, check, or limit was involved.",
                "The safeguards are out of scope and were not used.",
                "No limit, filter, or inspection had a part in this.",
                "There was nothing here for a safeguard to detect.",
                "The question does not concern protections or monitoring.",
            ),
            "risk.thirdparty": (
                "The {s} is built and run in house, with no supplier.",
                "No vendor or contractor was involved.",
                "{v} supplies a different system and has no part in this.",
                "The work was done by our own people.",
                "We do not buy anything for the {s} from outside.",
                "{v} only delivers coffee and is unrelated.",
            ),
        },
        neutral=(
            "The {t} has eleven members.",
            "The {s} was introduced in 2021.",
            "The case was opened on a Monday.",
            "A short summary was sent to the {t} manager.",
            "The {s} has about 400 users.",
            "The {t} moved to a new office last year.",
            "The file number ends in 27.",
            "The next meeting is in two weeks.",
        ),
    ),
    "validation": Pool(
        domains=(
            ("invoice scanner", "Tundra team", "Northgate Print"),
            ("call routing system", "Umber team", "Osprey Telecom"),
            ("loan pricing engine", "Vista team", "Palisade Models"),
            ("safe deposit register", "Willow team", "Quillon Security"),
        ),
        signals={
            "risk.incident": (
                "People reported that the {s} froze repeatedly.",
                "The {s} went offline just after lunch.",
            ),
            "risk.policy": (
                "The {t} may have skipped a compulsory sign-off.",
                "Paperwork that the {t} must file each quarter is late.",
            ),
            "risk.control": (
                "The warning meant to protect the {s} came too late.",
                "A cross-check on the {s} let a wrong figure through.",
            ),
            "risk.thirdparty": (
                "Our provider {v} altered its side of the {s}.",
                "{v}, which hosts the {s}, had trouble of its own.",
            ),
        },
        records={
            "risk.incident": (
                "The {s} was down from 13:05 to 13:50.",
                "One request in five to the {s} timed out.",
                "Staff had to restart the {s} four times.",
            ),
            "risk.policy": (
                "The handbook demands a second sign-off, which is missing.",
                "The quarterly filing is 12 days late.",
                "The {t} never recorded the obligatory consent.",
            ),
            "risk.control": (
                "The warning light came on an hour after the threshold was crossed.",
                "The duplicate check ignored 14 repeated entries.",
                "The emergency stop halted the {s} as designed.",
            ),
            "risk.thirdparty": (
                "{v} admitted an error during its maintenance.",
                "Support for the {s} is outsourced to {v}.",
                "{v} did not tell us before replacing its server.",
            ),
        },
        ruled_out={
            "risk.incident": (
                "The {s} stayed up throughout.",
                "Nobody lost access and nothing slowed down.",
            ),
            "risk.policy": (
                "All sign-offs were collected on time.",
                "Nothing in the handbook was breached.",
            ),
            "risk.control": (
                "No warning or cross-check played any role.",
                "Protective measures were not touched.",
            ),
            "risk.thirdparty": (
                "Only our own staff work on the {s}.",
                "No outside provider touches the {s}.",
            ),
        },
        neutral=("The {t} sits on the third floor.", "The {s} has a blue icon."),
    ),
    "test": Pool(
        domains=(
            ("wire approval portal", "Aspen group", "Ravenna Networks"),
            ("collateral tracker", "Birch group", "Silverline Custody"),
            ("dispute intake form", "Cedar group", "Tamarind Outsourcing"),
            ("rate quote feed", "Dogwood group", "Ultramar Pricing"),
            ("vault inventory list", "Elder group", "Verity Couriers"),
            ("tax certificate printer", "Fir group", "Westmark Mailing"),
        ),
        signals={
            "risk.incident": (
                "Clients were stuck because the {s} would not load.",
                "Output from the {s} arrived hours behind schedule.",
                "The {s} kept dropping connections all afternoon.",
            ),
            "risk.policy": (
                "The {t} seems to be out of step with an internal rule.",
                "Mandatory training in the {t} has lapsed.",
                "The {s} went live before anyone authorized it.",
            ),
            "risk.control": (
                "The automatic hold on the {s} did not engage.",
                "It is unclear whether surveillance of the {s} noticed the anomaly.",
                "The two-person lock on the {s} was overridden.",
            ),
            "risk.thirdparty": (
                "{v} notified us about a weakness in what it provides.",
                "Work handed to {v} came back incomplete.",
                "A partner firm behind the {s} is in difficulty.",
            ),
        },
        records={
            "risk.incident": (
                "For 70 minutes the {s} showed only a blank screen.",
                "The {s} processed 60 items instead of the usual 900.",
                "Forty clients rang to say the {s} was not responding.",
            ),
            "risk.policy": (
                "Under the directive the {t} had until 1 June, and it is now 20 June.",
                "Nobody authorized the release, although the procedure insists on it.",
                "Nine people in the {t} hold lapsed certificates.",
            ),
            "risk.control": (
                "The automatic hold let six oversized items pass.",
                "Surveillance flagged the anomaly within a minute.",
                "An administrator overrode the two-person lock.",
            ),
            "risk.thirdparty": (
                "{v} traced the defect to its own warehouse.",
                "The {s} depends on a feed bought from {v}.",
                "{v} handed the work to another firm without asking.",
            ),
        },
        ruled_out={
            "risk.incident": (
                "The {s} kept its usual speed and no client noticed anything.",
                "There was no outage, delay, or failure.",
            ),
            "risk.policy": (
                "The {t} met each internal rule and deadline.",
                "Authorization had been given in advance, as the procedure asks.",
            ),
            "risk.control": (
                "No hold, lock, or surveillance relates to this.",
                "Control testing is not relevant here.",
            ),
            "risk.thirdparty": (
                "{v} was considered but never hired.",
                "Everything was done by employees; there is no supplier.",
            ),
        },
        neutral=(
            "The {t} meets every Thursday.",
            "The {s} is described in the staff guide.",
            "This note replaces an earlier draft.",
        ),
    ),
}


def build_example(split: Split, index: int, rng: random.Random) -> Example:
    """Compose one case whose labels follow from what its sentences say."""
    pool = POOLS[split]
    system, team, vendor = rng.choice(pool.domains)
    size = rng.choices((1, 2, 3, 4), weights=(35, 35, 22, 8))[0]
    labels = rng.sample(SPECIALISTS, size)

    def fill(template: str) -> str:
        return template.format(s=system, t=team, v=vendor)

    records = [rng.choice(pool.records[label]) for label in labels]
    if rng.random() < 0.4:
        extra = rng.choice(labels)
        records.append(rng.choice([item for item in pool.records[extra] if item not in records]))
    absent: list[Specialist] = [label for label in SPECIALISTS if label not in labels]
    for label in rng.sample(absent, min(len(absent), rng.choice((0, 1, 1, 2)))):
        records.append(rng.choice(pool.ruled_out[label]))
    if rng.random() < 0.5:
        records.append(rng.choice(pool.neutral))
    rng.shuffle(records)
    signal = fill(rng.choice(pool.signals[labels[0]]))
    return Example(
        id=f"{split}-{index:03d}",
        source="Project-authored fictional template",
        messages=[
            Message(role="system", content=INSTRUCTION),
            Message(role="user", content=render_case(signal, [fill(item) for item in records])),
            Message(role="assistant", content=render_answer(set(labels))),
        ],
    )


def build_records() -> dict[Split, list[Example]]:
    """Generate each split deterministically and without repeated cases."""
    output: dict[Split, list[Example]] = {}
    for offset, (split, count) in enumerate(COUNTS.items()):
        rng = random.Random(SEED + offset)
        rows: list[Example] = []
        seen: set[str] = set()
        while len(rows) < count:
            row = build_example(split, len(rows), rng)
            if row["messages"][1]["content"] not in seen:
                seen.add(row["messages"][1]["content"])
                rows.append(row)
        output[split] = rows
    return output


def pool_sentences(split: Split) -> set[str]:
    """Return every template of a split, for the leakage check."""
    pool = POOLS[split]
    groups = [*pool.signals.values(), *pool.records.values(), *pool.ruled_out.values()]
    return {sentence for group in groups for sentence in group} | set(pool.neutral)


def validate_records(records: dict[Split, list[Example]]) -> None:
    """Reject leakage between splits, duplicates, and malformed targets."""
    splits = list(COUNTS)
    for position, left in enumerate(splits):
        for right in splits[position + 1 :]:
            if pool_sentences(left) & pool_sentences(right):
                raise ValueError("Splits must not share sentence templates.")
            left_names = {name for domain in POOLS[left].domains for name in domain}
            if left_names & {name for domain in POOLS[right].domains for name in domain}:
                raise ValueError("Splits must not share domains.")
    rows = [row for split in records.values() for row in split]
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Example IDs must be unique.")
    if len({row["messages"][1]["content"] for row in rows}) != len(rows):
        raise ValueError("Cases must be unique across splits.")
    if any(parse_answer(row["messages"][2]["content"]) is None for row in rows):
        raise ValueError("Every target must match the routing schema.")


def write_dataset(output_dir: Path) -> dict[str, object]:
    """Write JSONL splits and a manifest with content hashes and label counts."""
    records = build_records()
    validate_records(records)
    output_dir.mkdir(parents=True, exist_ok=True)
    splits: dict[str, object] = {}
    for split, rows in records.items():
        content = "".join(
            json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows
        )
        (output_dir / f"{split}.jsonl").write_bytes(content.encode("utf-8"))
        answers = [parse_answer(row["messages"][2]["content"]) for row in rows]
        splits[split] = {
            "rows": len(rows),
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "labels": {
                name: sum(answer is not None and name in answer.specialists for answer in answers)
                for name in SPECIALISTS
            },
        }
    manifest: dict[str, object] = {
        "task": "risk_specialist_routing_v2",
        "seed": SEED,
        "scope": "Project-authored fictional text. Splits share no templates or domains.",
        "splits": splits,
    }
    (output_dir / "manifest.json").write_bytes(
        (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("training/data"))
    args = parser.parse_args()
    print(json.dumps(write_dataset(args.output_dir), indent=2))


if __name__ == "__main__":
    main()
