"""Control rules that no agent, model, or prompt can override."""

import threading
from collections.abc import Callable
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from aetherforge_core.domain.agent_card import AgentCard, ExecutionMode
from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_dependency import TaskDependency
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.swarm.contracts import (
    AgentOutput,
    EvidenceItem,
    Finding,
    RecruitmentRequest,
    SwarmOutcome,
    SwarmStopped,
    TaskContext,
)
from aetherforge_core.swarm.engine import SwarmEngine
from aetherforge_core.swarm.memory_journal import MemoryJournal
from aetherforge_core.swarm.registry import SwarmRegistry

type Work = Callable[[TaskContext], AgentOutput]
FACT = EvidenceItem("fact-1", "event", "log", "Something happened.")
HIDDEN = EvidenceItem("hidden-1", "event", "chat", "A rumour.", approved=False)


class Worker:
    def __init__(
        self,
        name: str,
        capability: str,
        work: Work | None = None,
        *,
        mode: ExecutionMode = ExecutionMode.RULES,
        tools: tuple[str, ...] = (),
    ) -> None:
        self.card = AgentCard(uuid4(), name, "1.0.0", (capability,), tools, execution_mode=mode)
        self._work: Work = work or (lambda _: done())

    def execute(self, context: TaskContext) -> AgentOutput:
        return self._work(context)


def done(*citations: str, requests: tuple[RecruitmentRequest, ...] = ()) -> AgentOutput:
    return AgentOutput(Finding("note", "Work finished.", citations), requests=requests)


def fail(context: TaskContext) -> AgentOutput:
    raise RuntimeError("secret provider text")


def plan(*capabilities: str) -> TaskPlan:
    objective = uuid4()
    tasks = tuple(Task(uuid4(), objective, f"Do {item}", item, (item,)) for item in capabilities)
    edges = tuple(TaskDependency(b.id, a.id) for a, b in zip(tasks, tasks[1:]))
    return TaskPlan(objective, tasks, edges)


def run(
    agents: list[Worker],
    work: TaskPlan,
    *,
    retries: int = 2,
    calls: int = 5,
    recruitable: frozenset[str] = frozenset(),
) -> tuple[SwarmOutcome, MemoryJournal]:
    journal = MemoryJournal()
    engine = SwarmEngine(
        SwarmRegistry(agents), journal, RunLimits(60, retries, calls), recruitable=recruitable
    )
    return engine.run(objective="Test", plan=work, evidence=(FACT, HIDDEN)), journal


def text(journal: MemoryJournal) -> str:
    return "\n".join(entry.summary for entry in journal.entries)


def test_agents_share_findings_in_dependency_order_and_never_see_unapproved_evidence() -> None:
    seen: list[tuple[list[str], list[str]]] = []

    def look(context: TaskContext) -> AgentOutput:
        seen.append(
            ([item.id for item in context.evidence], [item.agent_name for item in context.findings])
        )
        return done("fact-1")

    outcome, _ = run([Worker("A", "a", look), Worker("B", "b", look)], plan("a", "b"))
    assert outcome.status == "awaiting_review"
    assert seen == [(["fact-1"], []), (["fact-1"], ["A"])]


def test_failed_agent_is_replaced_without_leaking_its_error() -> None:
    first = Worker("Clever", "a", fail, mode=ExecutionMode.MODEL)
    outcome, journal = run([Worker("Backup", "a"), first], plan("a"))
    assert outcome.status == "awaiting_review"
    assert [item.agent_name for item in outcome.findings] == ["Backup"]
    assert "Clever was replaced" in outcome.issues[0]
    assert "secret provider text" not in text(journal)


def test_no_replacement_is_used_when_the_retry_limit_is_zero() -> None:
    agents = [Worker("Clever", "a", fail, mode=ExecutionMode.MODEL), Worker("Backup", "a")]
    outcome, _ = run(agents, plan("a"), retries=0)
    assert outcome.status == "needs_investigation"
    assert not outcome.findings


@pytest.mark.parametrize("citation", ["hidden-1", "invented-9"])
def test_citing_unapproved_or_unknown_evidence_rejects_the_result(citation: str) -> None:
    outcome, _ = run([Worker("A", "a", lambda context: done(citation))], plan("a"))
    assert outcome.status == "needs_investigation"
    assert not outcome.findings


def test_missing_capability_escalates_before_any_work_starts() -> None:
    started: list[str] = []

    def note(context: TaskContext) -> AgentOutput:
        started.append("a")
        return done()

    outcome, journal = run([Worker("A", "a", note)], plan("a", "b"))
    assert outcome.status == "needs_investigation"
    assert "No available agent offers: b." in text(journal)
    assert not started


def test_tools_need_permission_and_stay_inside_the_call_budget() -> None:
    def use(name: str, times: int) -> Work:
        def work(context: TaskContext) -> AgentOutput:
            for _ in range(times):
                context.call_tool(name, lambda: 1, detail="test")
            return done()

        return work

    denied, journal = run([Worker("A", "a", use("shell", 1), tools=("read",))], plan("a"))
    assert denied.status == "needs_investigation"
    assert "its card does not allow" in text(journal)
    greedy, journal = run([Worker("A", "a", use("read", 9), tools=("read",))], plan("a"), calls=3)
    assert greedy.status == "needs_investigation"
    assert len(journal.calls) == 3


def test_recruited_work_runs_before_waiting_tasks_and_only_when_policy_allows() -> None:
    ask = RecruitmentRequest(("extra",), "more expertise is needed")
    agents = [
        Worker("A", "a", lambda context: done(requests=(ask,))),
        Worker("B", "b"),
        Worker("Extra", "extra"),
    ]
    granted, _ = run(agents, plan("a", "b"), recruitable=frozenset({"extra"}))
    assert [item.agent_name for item in granted.findings] == ["A", "Extra", "B"]
    refused, journal = run(agents, plan("a", "b"))
    assert [item.agent_name for item in refused.findings] == ["A", "B"]
    assert "may not be recruited" in text(journal)


def test_rework_is_bounded_and_prefers_another_agent_after_two_rejections() -> None:
    def judge(context: TaskContext) -> AgentOutput:
        request = RecruitmentRequest(("make", "judge"), "not good enough", rework=True)
        good = context.findings[-1].agent_name == "Second"
        return AgentOutput(
            Finding("verdict", "Checked."),
            requests=() if good else (request,),
            blocked_reason=None if good else "Still not good enough.",
        )

    agents = [
        Worker("First", "make", mode=ExecutionMode.MODEL),
        Worker("Second", "make"),
        Worker("Judge", "judge", judge),
    ]
    both = frozenset({"make", "judge"})
    outcome, _ = run(agents, plan("make", "judge"), retries=3, recruitable=both)
    makers = [item.agent_name for item in outcome.findings if item.capability == "make"]
    assert outcome.status == "awaiting_review"
    assert makers == ["First", "First", "Second"]
    # With no alternative the same agent keeps trying, but only up to the limit.
    alone, _ = run([agents[0], agents[2]], plan("make", "judge"), retries=3, recruitable=both)
    assert alone.status == "needs_investigation"
    assert sum(item.capability == "make" for item in alone.findings) == 4


def test_deadline_stops_the_swarm() -> None:
    now = iter([0.0, 1.0, 99.0, 99.0, 99.0])
    engine = SwarmEngine(
        SwarmRegistry([Worker("A", "a")]),
        MemoryJournal(),
        RunLimits(10, 0, 5),
        clock=lambda: next(now),
    )
    with pytest.raises(SwarmStopped):
        engine.run(objective="Test", plan=plan("a"))


def test_registry_ranks_by_published_facts_and_respects_availability() -> None:
    model = Worker("Model", "a", mode=ExecutionMode.MODEL)
    rules = Worker("Rules", "a")
    registry = SwarmRegistry([rules, model])
    assert [item.agent.card.name for item in registry.discover(("a",))] == ["Model", "Rules"]
    assert "no track record yet" in registry.discover(("a",))[0].reason
    history: dict[UUID, float] = {model.card.id: 0.0, rules.card.id: 1.0}
    offline = SwarmRegistry(
        [rules, model],
        reliability=lambda card: history[card.id],
        is_available=lambda card: card.name != "Model",
    )
    (only,) = offline.discover(("a",))
    assert only.agent.card.name == "Rules"
    assert "track record 100%" in only.reason


def fan_out(*capabilities: str) -> TaskPlan:
    """Independent tasks with no dependencies between them."""
    independent = plan(*capabilities)
    return TaskPlan(independent.objective_id, independent.tasks)


def test_independent_agents_work_at_the_same_time_and_report_in_plan_order() -> None:
    together = threading.Barrier(3, timeout=5)

    def meet(context: TaskContext) -> AgentOutput:
        together.wait()
        return done()

    engine = SwarmEngine(
        SwarmRegistry([Worker(name, name, meet) for name in "abc"]),
        MemoryJournal(),
        RunLimits(60, 0, 5),
        max_parallel=3,
    )
    outcome = engine.run(objective="Test", plan=fan_out("a", "b", "c"))
    assert outcome.status == "awaiting_review"
    assert [item.agent_name for item in outcome.findings] == ["a", "b", "c"]


def test_a_parallel_failure_is_replaced_and_shared_expertise_is_recruited_once() -> None:
    def ask_for_help(context: TaskContext) -> AgentOutput:
        return done(requests=(RecruitmentRequest(("c",), "both need it"),))

    agents = [
        Worker("A", "a", ask_for_help),
        Worker("Broken", "b", fail, mode=ExecutionMode.MODEL),
        Worker("B", "b", ask_for_help),
        Worker("C", "c"),
    ]
    engine = SwarmEngine(
        SwarmRegistry(agents),
        MemoryJournal(),
        RunLimits(60, 2, 9),
        recruitable=frozenset({"c"}),
        max_parallel=3,
    )
    outcome = engine.run(objective="Test", plan=fan_out("a", "b"))
    assert outcome.status == "awaiting_review"
    assert outcome.replacements == 1 and outcome.recruitments == 1
    assert sorted(item.agent_name for item in outcome.findings) == ["A", "B", "C"]
    assert not any("Unmet" in issue for issue in outcome.issues)


def test_an_optional_step_may_fail_without_ending_the_run() -> None:
    def with_optional_middle() -> TaskPlan:
        steps = plan("a", "b", "c")
        first, middle, last = steps.tasks
        return replace(steps, tasks=(first, replace(middle, optional=True), last))

    agents = [Worker("A", "a"), Worker("B", "b", fail), Worker("C", "c")]
    failed, _ = run(agents, with_optional_middle())
    missing, _ = run([agents[0], agents[2]], with_optional_middle())
    for outcome in (failed, missing):
        assert outcome.status == "awaiting_review"
        assert [item.agent_name for item in outcome.findings] == ["A", "C"]
        assert "optional step 'Do b' was skipped" in outcome.issues[0]
