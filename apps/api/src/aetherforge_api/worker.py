"""Polling worker that runs every workflow through the shared swarm engine."""

import argparse
import logging
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Any, cast
from uuid import UUID

from aetherforge_core.domain.run_limits import RunLimits
from aetherforge_core.domain.task_plan import TaskPlan
from aetherforge_core.repair.cases import read_source
from aetherforge_core.risk.agents import RISK_SCOPE
from aetherforge_core.risk.routing import KeywordRouter, TeamRouter
from aetherforge_core.risk.workflow import investigate, staff
from aetherforge_core.swarm.contracts import (
    Checkpoint,
    StructuredModel,
    SwarmAgent,
    SwarmOutcome,
    SwarmStopped,
)
from aetherforge_core.swarm.engine import SwarmEngine
from aetherforge_core.swarm.registry import SwarmRegistry
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from aetherforge_api.catalog import ROOT, approved_repair_cases, bundled_risk_cases
from aetherforge_api.checkpoint_store import load_checkpoint
from aetherforge_api.database import SessionLocal
from aetherforge_api.local_projects import LocalProjectReader
from aetherforge_api.meaning import Search, WordSearch, search_builder
from aetherforge_api.model_gateway import AdapterRouter, build_model
from aetherforge_api.models import RepositoryRecord, RunRecord
from aetherforge_api.own_agents import QUESTION_SCOPE, chosen_agents
from aetherforge_api.question_agents import RECRUITABLE as QUESTION_RECRUITABLE
from aetherforge_api.question_agents import (
    choose_specialists,
    plan_question,
    question_agents,
    question_report,
)
from aetherforge_api.registry import available_agent_ids, completion_rates
from aetherforge_api.repair_agents import (
    RECRUITABLE,
    REPAIR_SCOPE,
    RepairWorkspace,
    Verifier,
    choose_case,
    local_verifier,
    plan_repair,
    repair_agents,
)
from aetherforge_api.repo_source import Fetch, RepositoryError, fetch_snapshot, http_fetch
from aetherforge_api.repository_inspection import (
    BundledRepositoryReader,
    GitHubRepositoryReader,
    RepositoryReader,
    RepositorySnapshot,
)
from aetherforge_api.run_journal import PostgresJournal
from aetherforge_api.run_store import claim_next_queued_run
from aetherforge_api.runtime_limits import (
    HEARTBEAT_SECONDS,
    beat,
    expire_worker_run,
    recover_interrupted_run,
    release_run,
)
from aetherforge_api.settings import Settings, settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ClaimedRun:
    """The immutable inputs of a claimed run, detached from the database session."""

    id: UUID
    owner_id: UUID
    objective_id: UUID
    objective: str
    workflow: str
    limits: RunLimits
    options: dict[str, object]
    source_type: str
    provider_repo_id: str
    ref: str
    worker_token: UUID | None
    seconds_left: float
    base_revision: str | None
    # Set when an earlier worker was interrupted after it had made a plan.
    saved: Checkpoint | None

    def option(self, name: str) -> str | None:
        value = self.options.get(name)
        return value if isinstance(value, str) else None


class RunWorker:
    """Claim one queued run at a time and execute its temporary swarm."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        model: StructuredModel | None = None,
        router: TeamRouter | None = None,
        owner_id: UUID | None = None,
        repository_reader: RepositoryReader | None = None,
        verifier: Verifier | None = None,
        clock: Callable[[], float] = time.monotonic,
        max_parallel: int = 1,
        fetch: Fetch = http_fetch,
        heartbeat_seconds: float | None = None,
        search: Callable[[dict[str, str]], Search] = WordSearch,
    ) -> None:
        self._search = search
        self._heartbeat_seconds = heartbeat_seconds
        self._fetch = fetch
        self._max_parallel = max_parallel
        self._session_factory = session_factory
        self._model = model
        self._router = router or KeywordRouter()
        self._owner_id = owner_id
        self._repository_reader = repository_reader
        self._verifier = verifier or local_verifier(ROOT)
        self._clock = clock

    def run_once(self) -> bool:
        """Continue one interrupted run or start a queued one; false when there is neither."""
        with self._session_factory.begin() as session:
            record = recover_interrupted_run(session, owner_id=self._owner_id)
            if record is not None and record.status == "failed":
                return True
            if record is None:
                record = claim_next_queued_run(session, owner_id=self._owner_id)
            if record is None:
                return False
            run = _claimed(session, record)
        deadline = self._clock() + run.seconds_left
        journal = PostgresJournal(
            self._session_factory,
            owner_id=run.owner_id,
            run_id=run.id,
            worker_token=run.worker_token,
        )
        try:
            with self._heartbeat(run):
                if run.workflow == "question":
                    self._answer(run, journal, deadline)
                elif run.workflow == "risk":
                    self._investigate(run, journal, deadline)
                else:
                    self._repair(run, journal, deadline)
        except SwarmStopped:
            # Either a person cancelled the run, or its time ran out.
            if self._clock() >= deadline:
                with self._session_factory.begin() as session:
                    expire_worker_run(session, owner_id=run.owner_id, run_id=run.id)
            logger.info("Run %s stopped early", run.id)
        except KeyboardInterrupt:
            if run.worker_token is not None:
                with self._session_factory.begin() as session:
                    release_run(session, run_id=run.id, token=run.worker_token)
            raise
        except Exception as error:
            logger.error("Run %s failed (%s)", run.id, type(error).__name__)
            self._abandon(journal)
        return True

    def _investigate(self, run: ClaimedRun, journal: PostgresJournal, deadline: float) -> None:
        case_id = run.option("case_id")
        case = next((item for item in bundled_risk_cases() if item.id == case_id), None)
        if case is None:
            raise ValueError("The run names an unknown fictional case.")
        agents = staff(case, self._model, run.option("simulate_failure"))
        report, outcome = investigate(
            case,
            objective_id=run.objective_id,
            registry=self._registry(agents, RISK_SCOPE, run.owner_id),
            journal=journal,
            router=self._router,
            limits=run.limits,
            reviewer_note=run.option("reviewer_note"),
            clock=self._clock,
            deadline=deadline,
            max_parallel=self._max_parallel,
            saved=run.saved,
        )
        journal.finish(outcome.status, {**report.model_dump(), "team": _team(outcome)})

    def _answer(self, run: ClaimedRun, journal: PostgresJournal, deadline: float) -> None:
        model = self._model
        if model is not None and not model.may_receive_source:
            journal.event(
                "model.withheld",
                "The hosted model may not receive repository source, so rule-based agents "
                "will search only.",
            )
            model = None
        if getattr(model, "rate_limited", False):
            # The model object outlives a run; an earlier run's limit says nothing about this one.
            cast(Any, model).rate_limited = False
        try:
            snapshot = fetch_snapshot(
                run.option("repository_url") or "",
                self._fetch,
                # The rest of the answer must be about the code that was already read.
                commit=run.base_revision if run.saved else None,
            )
        except RepositoryError as error:
            journal.event("repository.unavailable", str(error))
            journal.finish("needs_investigation", {"issues": [str(error)]})
            return
        note = run.option("reviewer_note")
        objective = f"{run.objective} Reviewer feedback: {note}" if note else run.objective
        wanted = tuple(cast(list[str], run.options.get("agent_ids", [])))
        with self._session_factory.begin() as session:
            own = chosen_agents(session, owner_id=run.owner_id, wanted=wanted)
        search = self._search(snapshot.files)
        engine = SwarmEngine(
            self._registry(
                question_agents(snapshot, model, self._fetch, search, own),
                QUESTION_SCOPE,
                run.owner_id,
            ),
            journal,
            run.limits,
            recruitable=QUESTION_RECRUITABLE,
            clock=self._clock,
            deadline=deadline,
            max_parallel=self._max_parallel,
        )

        def plan() -> TaskPlan:
            specialists = choose_specialists(objective, model, journal)
            if len(own) < len(wanted):
                journal.event("team.reduced", "One of your agents no longer exists.")
            if own and model is None:
                journal.event("team.reduced", "Your own agents need an AI model, so they rest.")
            return plan_question(run.objective_id, specialists, own if model else ())

        outcome = _drive(engine, run, objective, plan)
        report = question_report(snapshot, outcome)
        if getattr(model, "rate_limited", False):
            limit = (
                "The model provider's request limit is used up, so parts were answered by rules."
            )
            report["issues"] = [limit, *outcome.issues]
        journal.finish(outcome.status, {**report, "team": _team(outcome)})

    def _repair(self, run: ClaimedRun, journal: PostgresJournal, deadline: float) -> None:
        cases = approved_repair_cases()
        model = self._model
        if model is not None and not model.may_receive_source:
            journal.event(
                "model.withheld",
                "The hosted model may not receive repository source, so rule-based agents "
                "will do the source work.",
            )
        source_model = model if model is not None and model.may_receive_source else None
        inspection = (
            next(
                (item.finding for item in run.saved.findings if item.finding.kind == "evidence"),
                None,
            )
            if run.saved
            else None
        )
        if inspection is not None:
            # The rest of the repair must be about the file that was already inspected.
            target = inspection.data.get("target")
            case = next((item for item in cases if item.target == target), None)
        else:
            case = choose_case(run.objective, cases, run.option("case_id"), model, journal)
        reader: RepositoryReader
        if case is not None and case.project is not None:
            reader = LocalProjectReader(case)
        elif self._repository_reader is not None:
            reader = self._repository_reader
        elif run.source_type == "bundled":
            bundled = tuple(item for item in cases if item.project is None)
            reader = BundledRepositoryReader(ROOT, bundled)
        else:
            reader = GitHubRepositoryReader()

        def inspect() -> RepositorySnapshot:
            if not run.provider_repo_id:
                raise ValueError("The repository is no longer active.")
            return reader.inspect(
                provider_repo_id=run.provider_repo_id,
                ref=run.ref,
                objective=run.objective,
                required_path=case.target if case else None,
            )

        root = case.root(ROOT) if case else ROOT
        workspace = RepairWorkspace(root, case, inspect, self._verifier)
        if inspection is not None and case is not None:
            workspace.source = read_source(root, case.target)
            workspace.revision = run.base_revision or ""
        note = run.option("reviewer_note")
        objective = f"{run.objective} Reviewer feedback: {note}" if note else run.objective
        engine = SwarmEngine(
            self._registry(repair_agents(workspace, source_model), REPAIR_SCOPE, run.owner_id),
            journal,
            run.limits,
            recruitable=RECRUITABLE,
            clock=self._clock,
            deadline=deadline,
        )
        outcome = _drive(
            engine, run, objective, lambda: plan_repair(run.objective_id, objective, case)
        )
        review = outcome.latest("python.review")
        journal.finish(
            outcome.status,
            {
                "case_id": case.id if case else None,
                "target": case.target if case else None,
                "patch_verified": outcome.status == "awaiting_review",
                "attempts": sum(item.capability == "python.test" for item in outcome.findings),
                "advisory_verdict": review.finding.data.get("verdict") if review else None,
                "issues": list(outcome.issues),
                "team": _team(outcome),
            },
        )

    def _registry(
        self, agents: tuple[SwarmAgent, ...], scope: str, owner_id: UUID
    ) -> SwarmRegistry:
        """Combine executable agents with the database's availability and track record."""
        with self._session_factory.begin() as session:
            allowed = available_agent_ids(session, scope=scope, owner_id=owner_id)
            rates = completion_rates(session)
        return SwarmRegistry(
            agents,
            reliability=lambda card: rates.get(card.id),
            is_available=lambda card: card.id in allowed and scope in card.authorization_scopes,
        )

    @contextmanager
    def _heartbeat(self, run: ClaimedRun) -> Generator[None]:
        """Show other workers that this one is alive, even during a long model call."""
        seconds, token = self._heartbeat_seconds, run.worker_token
        if seconds is None or token is None:
            yield
            return
        finished = threading.Event()

        def keep_beating() -> None:
            while not finished.wait(seconds):
                try:
                    with self._session_factory.begin() as session:
                        if not beat(session, run_id=run.id, token=token):
                            return
                except Exception as error:
                    # The database may be back at the next beat.
                    logger.warning("A heartbeat failed (%s)", type(error).__name__)

        thread = threading.Thread(target=keep_beating, name="heartbeat", daemon=True)
        thread.start()
        try:
            yield
        finally:
            finished.set()
            thread.join()

    @staticmethod
    def _abandon(journal: PostgresJournal) -> None:
        try:
            journal.event("run.failed_safely", "An unexpected error stopped the swarm.")
            journal.finish(
                "needs_investigation", {"issues": ["An unexpected error stopped the swarm."]}
            )
        except SwarmStopped:
            logger.info("The run had already ended")


def _claimed(session: Session, run: RunRecord) -> ClaimedRun:
    repository = session.scalar(
        select(RepositoryRecord).where(
            RepositoryRecord.id == run.repository_id,
            RepositoryRecord.owner_id == run.owner_id,
            RepositoryRecord.status == "active",
        )
    )
    deadline = run.worker_deadline_at
    if deadline is None:
        raise RuntimeError("A claimed run must have a deadline.")
    return ClaimedRun(
        id=run.id,
        owner_id=run.owner_id,
        objective_id=run.objective_id,
        objective=run.objective,
        workflow=run.workflow,
        limits=RunLimits(run.max_duration_seconds, run.max_retries, run.max_tool_calls),
        options=dict(run.options),
        source_type=repository.source_type if repository else "",
        provider_repo_id=repository.provider_repo_id if repository else "",
        ref=_ref(run, repository),
        worker_token=run.worker_token,
        seconds_left=(deadline - datetime.now(UTC)).total_seconds(),
        base_revision=run.base_revision,
        saved=load_checkpoint(session, run),
    )


def _drive(
    engine: SwarmEngine, run: ClaimedRun, objective: str, plan: Callable[[], TaskPlan]
) -> SwarmOutcome:
    """Continue from the saved results, or plan and start."""
    if run.saved is not None:
        return engine.resume(objective=objective, saved=run.saved)
    return engine.run(objective=objective, plan=plan())


def _ref(run: RunRecord, repository: RepositoryRecord | None) -> str:
    return run.base_revision or (repository.default_ref if repository else "")


def _team(outcome: SwarmOutcome) -> list[dict[str, str]]:
    members: dict[tuple[str, str], dict[str, str]] = {}
    for item in outcome.findings:
        members[item.agent_name, item.capability] = {
            "agent": item.agent_name,
            "capability": item.capability,
            "mode": item.execution_mode,
        }
    return list(members.values())


def build_worker(config: Settings) -> RunWorker:
    """Create a worker from local configuration, without contacting any provider."""
    token = config.github_token.get_secret_value() if config.github_token else ""
    return RunWorker(
        SessionLocal,
        fetch=partial(http_fetch, token=token),
        model=build_model(config),
        router=AdapterRouter(config.router_url) if config.router_url else None,
        # One local model answers one request at a time, so it gains nothing from more.
        heartbeat_seconds=HEARTBEAT_SECONDS,
        search=search_builder(config, SessionLocal),
        max_parallel=1 if config.model_provider == "ollama" else config.parallel_agents,
    )


def main() -> int:
    """Run the worker continuously, or claim at most one run with ``--once``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--once", action="store_true", help="process at most one queued run and exit"
    )
    parser.add_argument(
        "--drain", action="store_true", help="process queued runs until none are left, then exit"
    )
    parser.add_argument(
        "--poll-seconds", type=float, default=2.0, help="seconds to wait between empty-queue polls"
    )
    args = parser.parse_args()
    if args.poll_seconds <= 0:
        parser.error("--poll-seconds must be greater than zero")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    worker = build_worker(settings)
    logger.info(
        "Worker ready: model %s, router %s",
        f"{settings.model_provider}/{settings.model_name}"
        if settings.model_provider != "none"
        else "none (rule-based agents)",
        "fine-tuned adapter" if settings.router_url else "keyword rules",
    )
    if args.once:
        worker.run_once()
        return 0
    if args.drain:
        # Bounded, so a stream of new runs cannot keep one job alive for ever.
        for _ in range(20):
            if not worker.run_once():
                break
        return 0
    try:
        while True:
            if not worker.run_once():
                time.sleep(args.poll_seconds)
    except KeyboardInterrupt:
        logger.info("Worker stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
