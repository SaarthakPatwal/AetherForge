"""Rebuild an interrupted run from PostgreSQL so another worker can continue it."""

import re
from collections import defaultdict
from typing import Any, cast
from uuid import UUID

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.task import Task
from aetherforge_core.swarm.contracts import (
    AgentOutput,
    Checkpoint,
    CompletedFinding,
    Confidence,
    EvidenceItem,
    Finding,
    FollowUp,
    Progress,
    RecruitmentRequest,
    replacement_issue,
    skipped_issue,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aetherforge_api.models import (
    AgentCallRecord,
    EvidenceRecord,
    FindingRecord,
    PatchProposalRecord,
    RunRecord,
    TaskAssignmentRecord,
    TaskDependencyRecord,
    TaskRecord,
)
from aetherforge_api.test_execution_store import list_test_executions


def save_progress(run: RunRecord, progress: Progress) -> None:
    """Remember the engine's counters; every recorded result has now been acted on."""
    run.checkpoint = {
        "issues": list(progress.issues),
        "replacements": progress.replacements,
        "recruitments": progress.recruitments,
        "strikes": [[str(agent), item, count] for agent, item, count in progress.strikes],
        "follow_ups": {},
    }


def save_failure(
    run: RunRecord, task: Task, card: AgentCard, reason: str, will_retry: bool
) -> None:
    """Keep the failure visible even if the worker stops before its next checkpoint."""
    if not will_retry:
        if task.optional:
            save_skip(run, task, reason)
        return
    saved = _add_issue(run, replacement_issue(card, reason))
    run.checkpoint = {**saved, "replacements": saved.get("replacements", 0) + 1}


def save_skip(run: RunRecord, task: Task, reason: str) -> None:
    _add_issue(run, skipped_issue(task, reason))


def _add_issue(run: RunRecord, issue: str) -> dict[str, Any]:
    saved = cast(dict[str, Any], run.checkpoint or {})
    run.checkpoint = {**saved, "issues": [*saved.get("issues", ()), issue]}
    return cast(dict[str, Any], run.checkpoint)


def save_recruitment(run: RunRecord) -> None:
    saved = cast(dict[str, Any], run.checkpoint or {})
    run.checkpoint = {**saved, "recruitments": saved.get("recruitments", 0) + 1}


def save_follow_up(run: RunRecord, task_id: UUID, output: AgentOutput) -> None:
    """Remember what a result asked for until the engine has acted on it."""
    if not output.requests and output.blocked_reason is None:
        return
    saved = dict(run.checkpoint or {})
    waiting = dict(cast(dict[str, object], saved.get("follow_ups", {})))
    waiting[str(task_id)] = {
        "requests": [
            {"capabilities": list(item.capabilities), "reason": item.reason, "rework": item.rework}
            for item in output.requests
        ],
        "blocked_reason": output.blocked_reason,
    }
    run.checkpoint = {**saved, "follow_ups": waiting}


def load_checkpoint(session: Session, run: RunRecord) -> Checkpoint | None:
    """Return what the interrupted swarm had recorded, or ``None`` before it had a plan."""
    tasks = session.scalars(
        select(TaskRecord)
        .where(TaskRecord.run_id == run.id)
        .order_by(TaskRecord.created_at, TaskRecord.id)
    ).all()
    if not tasks:
        return None
    dependencies = session.scalars(
        select(TaskDependencyRecord).where(TaskDependencyRecord.run_id == run.id)
    )
    attempts = session.scalars(
        select(TaskAssignmentRecord)
        .where(TaskAssignmentRecord.run_id == run.id, TaskAssignmentRecord.status == "failed")
        .order_by(TaskAssignmentRecord.assigned_at, TaskAssignmentRecord.id)
    )
    calls = session.scalar(
        select(func.count()).select_from(AgentCallRecord).where(AgentCallRecord.run_id == run.id)
    )
    findings = _findings(session, run, {task.id: task for task in tasks})
    names = {item.task_id: item.agent_name for item in findings}
    saved = cast(dict[str, Any], run.checkpoint or {})
    return Checkpoint(
        tasks=tuple(
            Task(
                item.id,
                item.objective_id,
                item.title,
                item.description,
                tuple(item.required_capabilities),
                item.optional,
            )
            for item in tasks
        ),
        dependencies=tuple((item.task_id, item.depends_on_task_id) for item in dependencies),
        findings=findings,
        evidence=_evidence(session, run.id),
        skipped=frozenset(item.id for item in tasks if item.optional and item.status == "failed"),
        failed_attempts=tuple((item.task_id, item.agent_id) for item in attempts),
        follow_ups=tuple(
            FollowUp(
                UUID(task_id),
                names[UUID(task_id)],
                tuple(
                    RecruitmentRequest(
                        tuple(request["capabilities"]), request["reason"], request["rework"]
                    )
                    for request in item["requests"]
                ),
                item["blocked_reason"],
            )
            for task_id, item in saved.get("follow_ups", {}).items()
        ),
        calls=calls or 0,
        progress=Progress(
            issues=tuple(saved.get("issues", ())),
            replacements=saved.get("replacements", 0),
            recruitments=saved.get("recruitments", 0),
            strikes=tuple(
                (UUID(agent), item, count) for agent, item, count in saved.get("strikes", ())
            ),
        ),
    )


def _evidence(session: Session, run_id: UUID) -> tuple[EvidenceItem, ...]:
    """Every stored record was approved: agents never receive, or return, anything else."""
    rows = session.scalars(
        select(EvidenceRecord).where(
            EvidenceRecord.run_id == run_id, EvidenceRecord.citation_id.is_not(None)
        )
    ).all()

    def order(row: EvidenceRecord) -> tuple[object, ...]:
        # Items of one result share a timestamp; "E-1a2b3c-10" must follow "E-1a2b3c-9".
        parts = re.split(r"(\d+)$", str(row.citation_id))
        return row.created_at, parts[0], int(parts[1]) if len(parts) > 1 else 0

    return tuple(
        EvidenceItem(
            id=str(row.citation_id),
            kind=row.kind,
            source=row.source_ref,
            statement=row.summary,
            content_hash=row.content_hash,
            details=dict(row.details),
        )
        for row in sorted(rows, key=order)
    )


def _findings(
    session: Session, run: RunRecord, tasks: dict[UUID, TaskRecord]
) -> tuple[CompletedFinding, ...]:
    rows = session.scalars(
        select(FindingRecord)
        .where(FindingRecord.run_id == run.id)
        .order_by(FindingRecord.created_at, FindingRecord.id)
    ).all()
    artifacts = _repair_artifacts(session, run, rows) if run.workflow == "repair" else {}
    return tuple(
        CompletedFinding(
            task_id=row.task_id,
            capability=tasks[row.task_id].required_capabilities[0],
            agent_id=row.agent_id,
            agent_name=row.agent_name,
            agent_version=row.agent_version,
            execution_mode=row.execution_mode,
            finding=Finding(
                row.kind,
                row.summary,
                tuple(row.citations),
                cast(Confidence, row.confidence),
                {**row.data, **artifacts.get(row.id, {})},
            ),
        )
        for row in rows
    )


def _repair_artifacts(session: Session, run: RunRecord, rows: Any) -> dict[UUID, dict[str, object]]:
    """Put back the diffs and test logs, which are stored in their own tables."""
    diffs = {
        item.task_id: item.diff
        for item in session.scalars(
            select(PatchProposalRecord).where(PatchProposalRecord.run_id == run.id)
        )
    }
    phases: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    for item in list_test_executions(session, owner_id=run.owner_id, run_id=run.id) or ():
        phases[item.phase].append(
            {"exit_code": item.exit_code, "duration_ms": item.duration_ms, "output": item.output}
        )
    output: dict[UUID, dict[str, object]] = {}
    attempt = 0
    for row in rows:
        if row.kind == "patch":
            output[row.id] = {"diff": diffs[row.task_id]}
        elif row.kind == "test_result":
            baseline, patched = phases["baseline"][attempt], phases["patched"][attempt]
            attempt += 1
            output[row.id] = {
                "baseline": baseline,
                "patched": patched,
                "failure_output": "" if row.data.get("verified") else patched["output"],
            }
    return output
