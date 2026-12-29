"""In-memory journal for the database-free showcase, command line, and tests."""

from dataclasses import dataclass
from uuid import UUID

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.swarm.contracts import (
    AgentOutput,
    CallRecord,
    Progress,
    Selection,
    skipped_issue,
)


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One ordered audit line."""

    sequence: int
    event_type: str
    summary: str


class MemoryJournal:
    """Collects the same event stream that the PostgreSQL journal persists."""

    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []
        self.calls: list[CallRecord] = []

    def event(self, event_type: str, summary: str) -> None:
        self.entries.append(AuditEntry(len(self.entries) + 1, event_type, summary))

    def plan_recorded(self, plan: TaskPlan) -> None:
        self.event("plan.recorded", f"The coordinator planned {len(plan.tasks)} tasks.")

    def tasks_added(
        self,
        tasks: tuple[Task, ...],
        dependencies: tuple[tuple[UUID, UUID], ...],
        requested_by: str,
        reason: str,
    ) -> None:
        del dependencies
        self.event("recruitment.granted", describe_recruitment(tasks, requested_by, reason))

    def assigned(self, task: Task, selection: Selection) -> None:
        self.event("task.assigned", describe_assignment(task, selection))

    def started(self, task: Task, card: AgentCard) -> None:
        self.event("task.started", f"{card.name} started '{task.title}'.")

    def called(self, task: Task, card: AgentCard, record: CallRecord) -> None:
        del task
        self.calls.append(record)
        self.event(f"{record.kind}.called", describe_call(card, record))

    def completed(self, task: Task, card: AgentCard, output: AgentOutput) -> None:
        del task
        self.event("task.completed", describe_completion(card, output))

    def failed(self, task: Task, card: AgentCard, reason: str, will_retry: bool) -> None:
        self.event("task.failed", describe_failure(task, card, reason, will_retry))

    def skipped(self, task: Task, reason: str) -> None:
        self.event("task.skipped", skipped_issue(task, reason))

    def checkpoint(self, progress: Progress) -> None:
        """Nothing outlives this process, so there is nothing to continue from."""
        del progress


def describe_recruitment(tasks: tuple[Task, ...], requested_by: str, reason: str) -> str:
    wanted = ", ".join(item for task in tasks for item in task.required_capabilities)
    return f"{requested_by} recruited {wanted}: {reason}"


def describe_assignment(task: Task, selection: Selection) -> str:
    card = selection.agent.card
    return f"{card.name} v{card.version} selected for '{task.title}': {selection.reason}."


def describe_call(card: AgentCard, record: CallRecord) -> str:
    outcome = "succeeded" if record.succeeded else "failed"
    tokens = (
        f", {record.input_tokens} in / {record.output_tokens} out tokens"
        if record.kind == "model"
        else ""
    )
    return (
        f"{card.name} called {record.kind} {record.name}: {outcome} in "
        f"{record.duration_ms} ms{tokens} ({record.detail})."
    )


def describe_completion(card: AgentCard, output: AgentOutput) -> str:
    return (
        f"{card.name} submitted {output.finding.kind} finding with "
        f"{len(output.finding.citations)} citations."
    )


def describe_failure(task: Task, card: AgentCard, reason: str, will_retry: bool) -> str:
    next_step = "Recruiting a replacement." if will_retry else "No replacement is allowed."
    return f"{card.name} failed '{task.title}': {reason}. {next_step}"
