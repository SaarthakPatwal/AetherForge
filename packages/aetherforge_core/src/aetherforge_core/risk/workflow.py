"""Plan, staff, run, and consolidate one fictional risk investigation."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, cast
from uuid import UUID, uuid5

from pydantic import BaseModel

from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task import Task
from aetherforge_core.domain.task_dependency import TaskDependency
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.risk.agents import SPECIALIST_FOCUS, FaultInjectedAgent, risk_agents
from aetherforge_core.risk.catalog import RiskCase
from aetherforge_core.risk.routing import SPECIALISTS, KeywordRouter, RoutingDecision, TeamRouter
from aetherforge_core.swarm.contracts import (
    Checkpoint,
    StructuredModel,
    SwarmAgent,
    SwarmJournal,
    SwarmOutcome,
)
from aetherforge_core.swarm.engine import SwarmEngine
from aetherforge_core.swarm.registry import SwarmRegistry

RECRUITABLE = frozenset((*SPECIALISTS, "risk.graph", "risk.analyze"))
DEFAULT_LIMITS = RunLimits(max_duration_seconds=300, max_retries=3, max_tool_calls=30)


class Contradiction(BaseModel):
    evidence_ids: list[str]
    statements: list[str]


class RiskReport(BaseModel):
    """Provisional, code-assembled insight for a human reviewer."""

    case_id: str
    signal: str
    status: Literal["awaiting_review", "needs_investigation"]
    insight: str | None
    severity: str
    confidence: Literal["low", "moderate", "high"]
    confidence_reasons: list[str]
    cited_evidence: list[str]
    contradictions: list[Contradiction]
    unsupported_claims: list[str]
    open_questions: list[str]
    issues: list[str]


@dataclass(frozen=True, slots=True)
class RiskPlan:
    plan: TaskPlan
    routing: RoutingDecision


def plan_investigation(
    case: RiskCase, objective_id: UUID, router: TeamRouter, journal: SwarmJournal
) -> RiskPlan:
    """Let the router propose specialists; code owns the task graph around them."""
    statements = tuple(item.statement for item in case.approved_items())
    try:
        routing = router.route(case.signal, statements)
    except Exception as error:
        journal.event(
            "routing.fallback",
            f"The configured router failed ({type(error).__name__}); using keyword rules.",
        )
        routing = KeywordRouter().route(case.signal, statements)
    journal.event(
        "routing.decided",
        f"{routing.source} proposed {', '.join(routing.specialists)}: {routing.reason}",
    )

    def task(key: str, title: str, description: str, capability: str) -> Task:
        return Task(uuid5(objective_id, key), objective_id, title, description, (capability,))

    retrieve = task(
        "retrieve", "Retrieve approved evidence", "Load every approved record.", "risk.evidence"
    )
    specialists = [
        task(name, f"{SPECIALIST_FOCUS[name][0]} assessment", SPECIALIST_FOCUS[name][2], name)
        for name in routing.specialists
    ]
    analyze = task(
        "analyze", "Consolidate the insight", "Combine the specialists' findings.", "risk.analyze"
    )
    challenge = task(
        "challenge",
        "Challenge the insight",
        "Independently test the insight against the evidence.",
        "risk.challenge",
    )
    edges = [TaskDependency(item.id, retrieve.id) for item in specialists]
    edges += [TaskDependency(analyze.id, item.id) for item in specialists]
    edges.append(TaskDependency(challenge.id, analyze.id))
    plan = TaskPlan(objective_id, (retrieve, *specialists, analyze, challenge), tuple(edges))
    return RiskPlan(plan, routing)


def staff(
    case: RiskCase, model: StructuredModel | None, simulate_failure: str | None = None
) -> tuple[SwarmAgent, ...]:
    """Bind the case's agents, optionally breaking the preferred one on purpose."""
    agents = risk_agents(case, model)
    if simulate_failure is None:
        return agents
    ranked = SwarmRegistry(agents).discover((simulate_failure,))
    if not ranked:
        raise ValueError("The simulated failure names an unknown capability.")
    broken = ranked[0].agent.card.id
    return tuple(
        FaultInjectedAgent(item, simulate_failure) if item.card.id == broken else item
        for item in agents
    )


def investigate(
    case: RiskCase,
    *,
    objective_id: UUID,
    registry: SwarmRegistry,
    journal: SwarmJournal,
    router: TeamRouter,
    limits: RunLimits = DEFAULT_LIMITS,
    reviewer_note: str | None = None,
    clock: Callable[[], float] = time.monotonic,
    deadline: float | None = None,
    max_parallel: int = 1,
    saved: Checkpoint | None = None,
) -> tuple[RiskReport, SwarmOutcome]:
    """Run or continue one temporary swarm and stop at the human checkpoint."""
    objective = case.signal
    if reviewer_note:
        objective = f"{case.signal} Reviewer asked for further investigation of: {reviewer_note}"
    engine = SwarmEngine(
        registry,
        journal,
        limits,
        recruitable=RECRUITABLE,
        clock=clock,
        deadline=deadline,
        max_parallel=max_parallel,
    )
    if saved is not None:
        outcome = engine.resume(objective=objective, saved=saved)
    else:
        planned = plan_investigation(case, objective_id, router, journal)
        outcome = engine.run(objective=objective, plan=planned.plan)
    return build_report(case, outcome), outcome


def build_report(case: RiskCase, outcome: SwarmOutcome) -> RiskReport:
    """Consolidate accepted findings; confidence follows stated rules, not a model."""
    insight = outcome.latest("risk.analyze")
    challenge = outcome.latest("risk.challenge")
    challenge_data = challenge.finding.data if challenge else {}
    contradictions = [
        Contradiction.model_validate(item)
        for item in cast(list[object], challenge_data.get("contradictions", []))
    ]
    unsupported = [
        str(item) for item in cast(list[object], challenge_data.get("unsupported_claims", []))
    ]
    questions = [
        str(item)
        for item in cast(
            list[object], insight.finding.data.get("open_questions", []) if insight else []
        )
    ]
    withheld = len(case.evidence) - len(case.approved_evidence())
    if withheld:
        questions.append(f"{withheld} unapproved record(s) were not used. Should they be reviewed?")
    if contradictions:
        questions.append("Which side of each recorded conflict is correct?")

    approved = [item for item in outcome.evidence if item.approved]
    reasons: list[str] = []
    level = 2
    if len({item.source for item in approved}) < 3:
        level -= 1
        reasons.append("fewer than three independent sources support the insight")
    if contradictions:
        level -= 1
        reasons.append("approved records contradict each other")
    if outcome.replacements:
        level -= 1
        reasons.append("a specialist failed and was replaced by a backup")
    if insight is None or outcome.status != "awaiting_review":
        level = 0
        reasons.append("the swarm did not complete the investigation")
    labels: tuple[Literal["low", "moderate", "high"], ...] = ("low", "moderate", "high")
    return RiskReport(
        case_id=case.id,
        signal=case.signal,
        status=outcome.status,
        insight=insight.finding.summary if insight else None,
        severity=str(insight.finding.data.get("severity", "undetermined"))
        if insight
        else "undetermined",
        confidence=labels[max(0, level)],
        confidence_reasons=reasons or ["three or more consistent, independent sources"],
        cited_evidence=list(insight.finding.citations) if insight else [],
        contradictions=contradictions,
        unsupported_claims=unsupported,
        open_questions=list(dict.fromkeys(questions)),
        issues=list(outcome.issues),
    )
