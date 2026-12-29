"""Bounded, dependency-driven execution of a temporary agent swarm.

The engine owns every control decision: who may work, what they may see and
call, whether a result is accepted, and when to stop. Agents only do their task.
"""

import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from pydantic import BaseModel

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.swarm.contracts import (
    AgentOutput,
    BudgetExceeded,
    CallRecord,
    Checkpoint,
    CompletedFinding,
    EvidenceItem,
    ModelReply,
    ModelUnavailable,
    Progress,
    RecruitmentRequest,
    Selection,
    SimulatedFailure,
    StructuredModel,
    SwarmJournal,
    SwarmOutcome,
    SwarmStopped,
    ToolNotAllowed,
    replacement_issue,
    skipped_issue,
)
from aetherforge_core.swarm.registry import SwarmRegistry

MAX_TASKS = 24
_MAX_MODEL_INPUT_CHARS = 24_000
# An agent whose accepted work was sent back this many times is replaced.
_MAX_REWORK_STRIKES = 2


@dataclass(slots=True)
class _RunState:
    tasks: dict[UUID, Task]
    prerequisites: dict[UUID, set[UUID]]
    evidence: dict[str, EvidenceItem]
    done: set[UUID] = field(default_factory=set[UUID])
    findings: list[CompletedFinding] = field(default_factory=list[CompletedFinding])
    issues: list[str] = field(default_factory=list[str])
    strikes: Counter[tuple[UUID, str]] = field(default_factory=Counter[tuple[UUID, str]])
    unfit: set[tuple[UUID, str]] = field(default_factory=set[tuple[UUID, str]])
    replacements: int = 0
    recruitments: int = 0
    calls: int = 0
    failures: Counter[UUID] = field(default_factory=Counter[UUID])
    # Agents of one batch run on threads and share the call budget and the journal.
    lock: threading.Lock = field(default_factory=threading.Lock)

    @classmethod
    def restore(cls, saved: Checkpoint) -> _RunState:
        """Rebuild the state of an interrupted run from what was recorded."""
        state = cls(
            tasks={task.id: task for task in saved.tasks},
            prerequisites={task.id: set[UUID]() for task in saved.tasks},
            evidence={item.id: item for item in saved.evidence},
            done={item.task_id for item in saved.findings} | saved.skipped,
            findings=list(saved.findings),
            issues=list(saved.progress.issues),
            replacements=saved.progress.replacements,
            recruitments=saved.progress.recruitments,
            calls=saved.calls,
        )
        for dependent, prerequisite in saved.dependencies:
            state.prerequisites[dependent].add(prerequisite)
        for agent_id, capability, count in saved.progress.strikes:
            state.strikes[agent_id, capability] = count
        for task_id, agent_id in saved.failed_attempts:
            state.failures[task_id] += 1
            for capability in state.tasks[task_id].required_capabilities:
                state.unfit.add((agent_id, capability))
        return state

    def progress(self) -> Progress:
        return Progress(
            issues=tuple(self.issues),
            replacements=self.replacements,
            recruitments=self.recruitments,
            strikes=tuple((agent, item, count) for (agent, item), count in self.strikes.items()),
        )

    def approved_evidence(self) -> tuple[EvidenceItem, ...]:
        return tuple(item for item in self.evidence.values() if item.approved)

    def team(self) -> frozenset[str]:
        return frozenset(
            capability for task in self.tasks.values() for capability in task.required_capabilities
        )

    def ready(self) -> list[Task]:
        """Unfinished tasks whose prerequisites are all done, in plan order."""
        return [
            task
            for task_id, task in self.tasks.items()
            if task_id not in self.done and self.prerequisites[task_id] <= self.done
        ]


class _BoundedContext:
    """Per-task view that enforces the card's tools and the run's call budget."""

    def __init__(
        self,
        *,
        objective: str,
        task: Task,
        card: AgentCard,
        state: _RunState,
        limits: RunLimits,
        journal: SwarmJournal,
        clock: Callable[[], float],
    ) -> None:
        self.objective = objective
        self.task = task
        self.evidence = state.approved_evidence()
        self.findings = tuple(state.findings)
        self.team = state.team()
        self._card = card
        self._state = state
        self._limits = limits
        self._journal = journal
        self._clock = clock

    def call_tool[T](self, name: str, action: Callable[[], T], *, detail: str) -> T:
        if name not in self._card.allowed_tools:
            with self._state.lock:
                self._journal.event(
                    "tool.denied",
                    f"{self._card.name} requested {name}, which its card does not allow.",
                )
            raise ToolNotAllowed(f"Tool {name} is not permitted for this agent.")
        self._spend()
        started = self._clock()
        try:
            result = action()
        except Exception as error:
            self._record(
                CallRecord("tool", name, False, self._elapsed(started), type(error).__name__)
            )
            raise
        self._record(CallRecord("tool", name, True, self._elapsed(started), detail))
        return result

    def ask_model[T: BaseModel](
        self,
        model: StructuredModel,
        *,
        system: str,
        user: str,
        schema: type[T],
        max_tokens: int = 700,
        variation: int = 0,
    ) -> T:
        if len(system) + len(user) > _MAX_MODEL_INPUT_CHARS:
            raise ModelUnavailable("The model input exceeded the size limit.")
        self._spend()
        started = self._clock()
        try:
            reply: ModelReply[T] = model.complete(
                system=system,
                user=user,
                schema=schema,
                max_tokens=max_tokens,
                variation=variation,
            )
        except Exception as error:
            self._record(
                CallRecord(
                    "model", model.model_id, False, self._elapsed(started), type(error).__name__
                )
            )
            raise
        self._record(
            CallRecord(
                "model",
                reply.model_id,
                True,
                self._elapsed(started),
                f"validated {schema.__name__}",
                reply.input_tokens,
                reply.output_tokens,
            )
        )
        return reply.value

    def _spend(self) -> None:
        with self._state.lock:
            if self._state.calls >= self._limits.max_tool_calls:
                raise BudgetExceeded("The run used its tool and model call budget.")
            self._state.calls += 1

    def _elapsed(self, started: float) -> int:
        return max(0, round((self._clock() - started) * 1000))

    def _record(self, record: CallRecord) -> None:
        with self._state.lock:
            self._journal.called(self.task, self._card, record)


class SwarmEngine:
    """Run a plan with dynamic recruitment, replacement, and rework."""

    def __init__(
        self,
        registry: SwarmRegistry,
        journal: SwarmJournal,
        limits: RunLimits,
        *,
        recruitable: frozenset[str] = frozenset(),
        clock: Callable[[], float] = time.monotonic,
        deadline: float | None = None,
        max_parallel: int = 1,
    ) -> None:
        if max_parallel < 1:
            raise ValueError("At least one agent must be allowed to work.")
        self._max_parallel = max_parallel
        self._registry = registry
        self._journal = journal
        self._limits = limits
        self._recruitable = recruitable
        self._clock = clock
        self._deadline = deadline if deadline is not None else clock() + limits.max_duration_seconds

    def run(
        self, *, objective: str, plan: TaskPlan, evidence: tuple[EvidenceItem, ...] = ()
    ) -> SwarmOutcome:
        """Execute until every task is done or the swarm must escalate to a person."""
        state = _RunState(
            tasks={task.id: task for task in plan.tasks},
            prerequisites={task.id: set[UUID]() for task in plan.tasks},
            evidence={item.id: item for item in evidence},
        )
        if len(state.evidence) != len(evidence):
            raise ValueError("Evidence IDs must be unique.")
        if len(plan.tasks) > MAX_TASKS:
            raise ValueError("The plan exceeds the task limit.")
        for edge in plan.dependencies:
            state.prerequisites[edge.task_id].add(edge.depends_on_task_id)
        self._journal.plan_recorded(plan)
        withheld = sum(not item.approved for item in evidence)
        if evidence:
            self._journal.event(
                "evidence.authorized",
                f"{len(evidence) - withheld} approved evidence items are visible to the swarm; "
                f"{withheld} unapproved items were withheld.",
            )

        # Fail before spending anything if the marketplace cannot staff the plan.
        missing = sorted(
            {
                capability
                for task in plan.tasks
                if not task.optional and not self._registry.discover(task.required_capabilities)
                for capability in task.required_capabilities
            }
        )
        if missing:
            return self._escalate(state, f"No available agent offers: {', '.join(missing)}.")

        return self._drive(objective, state)

    def resume(self, *, objective: str, saved: Checkpoint) -> SwarmOutcome:
        """Continue an interrupted run. Finished tasks and their results are kept."""
        state = _RunState.restore(saved)
        problems: list[str] = []
        for item in saved.follow_ups:
            # The interruption may have come after some of these requests were granted.
            waiting = tuple(
                request
                for request in item.requests
                if not self._already_granted(item.task_id, request, state)
            )
            granted = len(waiting) < len(item.requests)
            problem = self._settle(
                state.tasks[item.task_id],
                item.agent_name,
                waiting,
                None if granted else item.blocked_reason,
                state,
            )
            if problem is not None:
                problems.append(problem)
        self._journal.checkpoint(state.progress())
        if problems:
            return self._escalate(state, problems[0])
        return self._drive(objective, state)

    @staticmethod
    def _already_granted(task_id: UUID, request: RecruitmentRequest, state: _RunState) -> bool:
        return any(
            task_id in state.prerequisites[task.id]
            and task.required_capabilities == request.capabilities[:1]
            and task.description == request.reason
            for task in state.tasks.values()
        )

    def _drive(self, objective: str, state: _RunState) -> SwarmOutcome:
        while ready := state.ready():
            problem = self._run_batch(objective, ready[: self._max_parallel], state)
            self._journal.checkpoint(state.progress())
            if problem is not None:
                return self._escalate(state, problem)
        if len(state.done) != len(state.tasks):
            return self._escalate(state, "Some tasks could never become ready.")
        self._journal.event(
            "swarm.finished", f"All {len(state.done)} tasks completed; a person must now decide."
        )
        return self._outcome(state, "awaiting_review")

    def _run_batch(self, objective: str, tasks: list[Task], state: _RunState) -> str | None:
        """Run independent tasks together; return a reason to escalate.

        Choosing agents and accepting results happen one at a time in plan order, so
        only the agents' own work overlaps. A failed task stays ready and is retried
        with a replacement in the next round.
        """
        jobs: list[tuple[Task, Selection, _BoundedContext]] = []
        for task in tasks:
            selection = self._select(task, state)
            if selection is None and task.optional:
                reason = "nobody is available for it"
                self._journal.skipped(task, reason)
                self._skip(task, reason, state)
                continue
            if selection is None:
                return f"No remaining agent can complete '{task.title}'."
            self._check_time()
            with state.lock:
                self._journal.assigned(task, selection)
                self._journal.started(task, selection.agent.card)
            context = _BoundedContext(
                objective=objective,
                task=task,
                card=selection.agent.card,
                state=state,
                limits=self._limits,
                journal=self._journal,
                clock=self._clock,
            )
            jobs.append((task, selection, context))

        def execute(job: tuple[Task, Selection, _BoundedContext]) -> AgentOutput | Exception:
            try:
                return job[1].agent.execute(job[2])
            except Exception as error:
                return error

        if not jobs:
            return None
        if len(jobs) == 1:
            results = [execute(jobs[0])]
        else:
            with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
                results = list(pool.map(execute, jobs))

        problems: list[str] = []
        for (task, selection, _), result in zip(jobs, results, strict=True):
            card = selection.agent.card
            try:
                if isinstance(result, Exception):
                    raise result
                self._check_time()
                self._validate(result, state)
            except SwarmStopped:
                raise
            except BudgetExceeded as error:
                self._journal.failed(task, card, str(error), False)
                problems.append(str(error))
                continue
            except Exception as error:
                state.failures[task.id] += 1
                for capability in task.required_capabilities:
                    state.unfit.add((card.id, capability))
                retry = state.failures[task.id] <= self._limits.max_retries and self._select(
                    task, state
                )
                # Exception text may contain provider or repository data; record a safe reason.
                self._journal.failed(task, card, _safe_reason(error), bool(retry))
                if not retry and task.optional:
                    self._skip(task, _safe_reason(error), state)
                    continue
                if not retry:
                    problems.append(
                        f"{card.name} failed '{task.title}' and no replacement was allowed."
                    )
                    continue
                state.replacements += 1
                state.issues.append(replacement_issue(card, _safe_reason(error)))
                continue
            problem = self._accept(task, card, result, state)
            if problem is not None:
                problems.append(problem)
        return problems[0] if problems else None

    @staticmethod
    def _skip(task: Task, reason: str, state: _RunState) -> None:
        """Let the run continue, and tell the person what is missing."""
        state.done.add(task.id)
        state.issues.append(skipped_issue(task, reason))

    def _select(self, task: Task, state: _RunState) -> Selection | None:
        """Prefer an agent whose work was not repeatedly sent back; never a failed one."""
        fallback = None
        for selection in self._registry.discover(task.required_capabilities):
            pairs = [(selection.agent.card.id, item) for item in task.required_capabilities]
            if any(pair in state.unfit for pair in pairs):
                continue
            if all(state.strikes[pair] < _MAX_REWORK_STRIKES for pair in pairs):
                return selection
            fallback = fallback or selection
        # With nobody else available, the same agent may retry until the limit is used up.
        return fallback

    def _validate(self, output: AgentOutput, state: _RunState) -> None:
        """Reject results that cite unseen or unapproved evidence."""
        new_ids = [item.id for item in output.evidence]
        if len(new_ids) != len(set(new_ids)) or set(new_ids) & set(state.evidence):
            raise ValueError("Agent returned duplicate evidence IDs.")
        visible = {item.id for item in state.approved_evidence()} | {
            item.id for item in output.evidence if item.approved
        }
        if not set(output.finding.citations) <= visible:
            raise PermissionError("Agent cited evidence it is not authorized to use.")

    def _accept(
        self,
        task: Task,
        card: AgentCard,
        output: AgentOutput,
        state: _RunState,
    ) -> str | None:
        self._journal.completed(task, card, output)
        state.done.add(task.id)
        state.evidence.update({item.id: item for item in output.evidence})
        state.findings.append(
            CompletedFinding(
                task_id=task.id,
                capability=task.required_capabilities[0],
                agent_id=card.id,
                agent_name=card.name,
                agent_version=card.version,
                execution_mode=card.execution_mode.value,
                finding=output.finding,
            )
        )
        return self._settle(task, card.name, output.requests, output.blocked_reason, state)

    def _settle(
        self,
        task: Task,
        agent_name: str,
        requests: tuple[RecruitmentRequest, ...],
        blocked_reason: str | None,
        state: _RunState,
    ) -> str | None:
        """Act on what an accepted result asked for; return a reason to escalate."""
        granted = [self._recruit(task, agent_name, request, state) for request in requests]
        return None if any(granted) else blocked_reason

    def _recruit(
        self,
        task: Task,
        agent_name: str,
        request: RecruitmentRequest,
        state: _RunState,
    ) -> bool:
        """Grant a request only within policy, retry, and size limits."""
        wanted = ", ".join(request.capabilities)
        denial = None
        if not set(request.capabilities) <= self._recruitable:
            denial = "that capability may not be recruited in this workflow"
        elif not request.rework and set(request.capabilities) <= state.team():
            # Nothing is missing, so this is not an open issue for the reviewer.
            self._journal.event(
                "recruitment.shared", f"{agent_name} asked for {wanted}, which is on the team."
            )
            return False
        elif state.recruitments >= self._limits.max_retries:
            denial = "the run's recruitment limit is used up"
        elif len(state.tasks) + len(request.capabilities) > MAX_TASKS:
            denial = "the task limit is reached"
        if denial is None and request.rework:
            self._strike(request, state)
        if denial is None and any(
            self._select(self._draft(task, capability, request.reason), state) is None
            for capability in request.capabilities
        ):
            denial = "no suitable agent is available"
        if denial is not None:
            self._journal.event(
                "recruitment.denied", f"{agent_name} asked for {wanted}, but {denial}."
            )
            state.issues.append(f"Unmet request for {wanted}: {request.reason}")
            return False

        added = tuple(self._draft(task, item, request.reason) for item in request.capabilities)
        waiting = [key for key, needs in state.prerequisites.items() if task.id in needs]
        edges = [(added[0].id, task.id)]
        edges += [(later.id, earlier.id) for earlier, later in zip(added, added[1:])]
        edges += [(dependent, added[-1].id) for dependent in waiting if dependent not in state.done]
        for item in added:
            state.tasks[item.id] = item
            state.prerequisites[item.id] = set()
        for dependent, prerequisite in edges:
            state.prerequisites[dependent].add(prerequisite)
        state.recruitments += 1
        self._journal.tasks_added(added, tuple(edges), agent_name, request.reason)
        return True

    @staticmethod
    def _strike(request: RecruitmentRequest, state: _RunState) -> None:
        """Hold the agent whose latest work was sent back accountable for it."""
        capability = request.capabilities[0]
        author = next(
            (item for item in reversed(state.findings) if item.capability == capability), None
        )
        if author is not None:
            state.strikes[author.agent_id, capability] += 1

    @staticmethod
    def _draft(task: Task, capability: str, reason: str) -> Task:
        return Task(
            id=uuid4(),
            objective_id=task.objective_id,
            title=f"Follow-up work: {capability}",
            description=reason,
            required_capabilities=(capability,),
        )

    def _check_time(self) -> None:
        if self._clock() >= self._deadline:
            raise SwarmStopped("The run exceeded its duration limit.")

    def _escalate(self, state: _RunState, reason: str) -> SwarmOutcome:
        state.issues.append(reason)
        self._journal.event("swarm.escalated", f"{reason} A person must investigate.")
        return self._outcome(state, "needs_investigation")

    @staticmethod
    def _outcome(state: _RunState, status: str) -> SwarmOutcome:
        return SwarmOutcome(
            status="awaiting_review" if status == "awaiting_review" else "needs_investigation",
            findings=tuple(state.findings),
            evidence=tuple(state.evidence.values()),
            issues=tuple(state.issues),
            replacements=state.replacements,
            recruitments=state.recruitments,
            calls_used=state.calls,
        )


def _safe_reason(error: Exception) -> str:
    reasons: dict[type[Exception], str] = {
        ModelUnavailable: "the model gave no usable answer",
        ToolNotAllowed: "it requested a tool it may not use",
        PermissionError: "it cited evidence it is not authorized to use",
        TimeoutError: "it timed out",
        SimulatedFailure: "a failure simulated on purpose by the operator",
    }
    return reasons.get(type(error), f"an execution error ({type(error).__name__})")
