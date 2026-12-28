"""Typed messages exchanged by the engine, its agents, and the audit journal."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_plan import TaskPlan

Confidence = Literal["low", "moderate", "high"]
OutcomeStatus = Literal["awaiting_review", "needs_investigation"]


class SwarmStopped(RuntimeError):
    """The run was cancelled or timed out, so no further work may be recorded."""


class BudgetExceeded(RuntimeError):
    """The run used its complete allowance of tool and model calls."""


class ToolNotAllowed(PermissionError):
    """An agent asked for a tool that its published card does not permit."""


class SimulatedFailure(RuntimeError):
    """An operator deliberately broke this agent to rehearse recovery."""


class ModelUnavailable(RuntimeError):
    """A model call failed, was refused, or returned output that did not validate."""


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """One citable fact. Only approved items are ever shown to an agent."""

    id: str
    kind: str
    source: str
    statement: str
    approved: bool = True
    content_hash: str | None = None
    details: dict[str, object] = field(default_factory=dict[str, object])

    def __post_init__(self) -> None:
        if not all(value.strip() for value in (self.id, self.kind, self.source, self.statement)):
            raise ValueError("Evidence id, kind, source, and statement are required.")


@dataclass(frozen=True, slots=True)
class Finding:
    """An agent's typed result, passed to every later agent in the swarm."""

    kind: str
    summary: str
    citations: tuple[str, ...] = ()
    confidence: Confidence = "moderate"
    data: dict[str, object] = field(default_factory=dict[str, object])

    def __post_init__(self) -> None:
        if not self.kind.strip() or not self.summary.strip():
            raise ValueError("Finding kind and summary are required.")


@dataclass(frozen=True, slots=True)
class RecruitmentRequest:
    """An agent's request for more expertise.

    Capabilities run in order after the requesting task and before anything that
    was waiting on it, which is also how rework (repair again, test again) happens.
    """

    capabilities: tuple[str, ...]
    reason: str
    rework: bool = False

    def __post_init__(self) -> None:
        if not self.capabilities or not self.reason.strip():
            raise ValueError("A recruitment request needs capabilities and a reason.")


@dataclass(frozen=True, slots=True)
class AgentOutput:
    """Everything one agent hands back to the engine."""

    finding: Finding
    evidence: tuple[EvidenceItem, ...] = ()
    requests: tuple[RecruitmentRequest, ...] = ()
    # Set when the work cannot proceed unless one of the requests is granted.
    blocked_reason: str | None = None


@dataclass(frozen=True, slots=True)
class CompletedFinding:
    """A finding together with the agent and task that produced it."""

    task_id: UUID
    capability: str
    agent_id: UUID
    agent_name: str
    agent_version: str
    execution_mode: str
    finding: Finding


@dataclass(frozen=True, slots=True)
class ModelReply[T: BaseModel]:
    """A validated model answer with its measured usage."""

    value: T
    model_id: str
    input_tokens: int
    output_tokens: int


class StructuredModel(Protocol):
    """A model that can only answer in a caller-supplied schema."""

    @property
    def model_id(self) -> str: ...

    @property
    def is_local(self) -> bool: ...

    @property
    def may_receive_source(self) -> bool: ...

    def complete[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], max_tokens: int, variation: int = 0
    ) -> ModelReply[T]:
        """Answer reproducibly at variation 0; a higher number asks for a different answer."""
        ...


@dataclass(frozen=True, slots=True)
class CallRecord:
    """Audit entry for one tool or model call, whether or not it succeeded."""

    kind: Literal["tool", "model"]
    name: str
    succeeded: bool
    duration_ms: int
    detail: str
    input_tokens: int = 0
    output_tokens: int = 0


class TaskContext(Protocol):
    """The only surface through which an agent can see data or cause effects."""

    @property
    def objective(self) -> str: ...

    @property
    def task(self) -> Task: ...

    @property
    def evidence(self) -> tuple[EvidenceItem, ...]: ...

    @property
    def findings(self) -> tuple[CompletedFinding, ...]: ...

    @property
    def team(self) -> frozenset[str]: ...

    def call_tool[T](self, name: str, action: Callable[[], T], *, detail: str) -> T: ...

    def ask_model[T: BaseModel](
        self,
        model: StructuredModel,
        *,
        system: str,
        user: str,
        schema: type[T],
        max_tokens: int = 700,
        variation: int = 0,
    ) -> T: ...


class SwarmAgent(Protocol):
    """An executable agent: a published card plus the code that does the work."""

    @property
    def card(self) -> AgentCard: ...

    def execute(self, context: TaskContext) -> AgentOutput: ...


@dataclass(frozen=True, slots=True)
class Selection:
    """The chosen agent and a reviewer-readable explanation of the choice."""

    agent: SwarmAgent
    score: float
    reason: str


class SwarmJournal(Protocol):
    """Durable or in-memory audit log. Any method may raise ``SwarmStopped``."""

    def plan_recorded(self, plan: TaskPlan) -> None: ...

    def tasks_added(
        self,
        tasks: tuple[Task, ...],
        dependencies: tuple[tuple[UUID, UUID], ...],
        requested_by: str,
        reason: str,
    ) -> None: ...

    def assigned(self, task: Task, selection: Selection) -> None: ...

    def started(self, task: Task, card: AgentCard) -> None: ...

    def called(self, task: Task, card: AgentCard, record: CallRecord) -> None: ...

    def completed(self, task: Task, card: AgentCard, output: AgentOutput) -> None: ...

    def failed(self, task: Task, card: AgentCard, reason: str, will_retry: bool) -> None: ...

    def event(self, event_type: str, summary: str) -> None: ...


@dataclass(frozen=True, slots=True)
class SwarmOutcome:
    """The engine's result. A person, not the engine, makes the final decision."""

    status: OutcomeStatus
    findings: tuple[CompletedFinding, ...]
    evidence: tuple[EvidenceItem, ...]
    issues: tuple[str, ...]
    replacements: int
    recruitments: int
    calls_used: int

    def latest(self, capability: str) -> CompletedFinding | None:
        """Return the newest finding for a capability, after any rework."""
        return next(
            (item for item in reversed(self.findings) if item.capability == capability), None
        )
