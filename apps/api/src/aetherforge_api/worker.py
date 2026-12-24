"""Polling worker for the deterministic local planning workflow."""

import argparse
import logging
import time
from collections.abc import Callable
from uuid import UUID

from aetherforge_core.domain.planner_model import PlannerModel
from sqlalchemy.orm import Session, sessionmaker

from aetherforge_api import pagination_agent
from aetherforge_api.automated_review_store import save_automated_review
from aetherforge_api.automated_reviewer import FixedPolicyReviewer, Reviewer, build_reviewer
from aetherforge_api.database import SessionLocal
from aetherforge_api.inspection_store import (
    complete_repository_inspection,
    fail_repository_inspection,
    start_repository_inspection,
)
from aetherforge_api.model_planner import build_planner
from aetherforge_api.planning import fail_planning_run, persist_run_plan
from aetherforge_api.repository_inspection import (
    GitHubRepositoryReader,
    RepositoryReader,
    build_evidence_drafts,
)
from aetherforge_api.run_store import claim_next_queued_run
from aetherforge_api.runtime_limits import expire_worker_run, recover_overdue_worker_run
from aetherforge_api.settings import settings

logger = logging.getLogger(__name__)


class RunWorker:
    """Claim queued runs and pass them through the configured planner model."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        planner_model: PlannerModel,
        *,
        owner_id: UUID | None = None,
        repository_reader: RepositoryReader | None = None,
        reviewer: Reviewer | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._session_factory = session_factory
        self._planner_model = planner_model
        self._owner_id = owner_id
        self._repository_reader = repository_reader or GitHubRepositoryReader()
        self._reviewer = reviewer or FixedPolicyReviewer()
        self._clock = clock

    def run_once(self) -> bool:
        """Process one queued run; return false when the queue is empty."""
        with self._session_factory.begin() as session:
            if recover_overdue_worker_run(session, owner_id=self._owner_id):
                return True
        with self._session_factory.begin() as session:
            run = claim_next_queued_run(session, owner_id=self._owner_id)
            if run is None:
                return False
            run_id = run.id
            owner_id = run.owner_id
            objective_id = run.objective_id
            objective = run.objective
            deadline = self._clock() + run.max_duration_seconds

        try:
            plan = self._planner_model.create_plan(
                objective_id=objective_id,
                objective=objective,
            )
            if self._expire_if_due(owner_id, run_id, deadline):
                return True
            with self._session_factory.begin() as session:
                result = persist_run_plan(
                    session,
                    owner_id=owner_id,
                    run_id=run_id,
                    plan=plan,
                )
                needs_investigation = result.status == "needs_investigation"
        except Exception as error:
            if self._expire_if_due(owner_id, run_id, deadline):
                return True
            logger.error("Planning failed for run %s (%s)", run_id, type(error).__name__)
            with self._session_factory.begin() as session:
                fail_planning_run(session, owner_id=owner_id, run_id=run_id)
            return True

        if needs_investigation:
            logger.warning("No eligible agent matched the plan for run %s", run_id)
            return True

        if self._expire_if_due(owner_id, run_id, deadline):
            return True
        context = None
        try:
            with self._session_factory.begin() as session:
                context = start_repository_inspection(
                    session,
                    owner_id=owner_id,
                    run_id=run_id,
                )
            if context is None:
                raise RuntimeError("Inspection task was unavailable.")

            snapshot = self._repository_reader.inspect(
                provider_repo_id=context.provider_repo_id,
                ref=context.ref,
                objective=context.objective,
            )
            if self._expire_if_due(owner_id, run_id, deadline):
                return True
            evidence_drafts = build_evidence_drafts(
                task_id=context.task_id,
                snapshot=snapshot,
                objective=context.objective,
            )
            with self._session_factory.begin() as session:
                complete_repository_inspection(
                    session,
                    context=context,
                    snapshot=snapshot,
                    evidence_drafts=evidence_drafts,
                )
        except Exception as error:
            if self._expire_if_due(owner_id, run_id, deadline):
                return True
            logger.error(
                "Repository inspection failed for run %s (%s)",
                run_id,
                type(error).__name__,
            )
            with self._session_factory.begin() as session:
                fail_repository_inspection(
                    session,
                    owner_id=owner_id,
                    run_id=run_id,
                    task_id=context.task_id if context is not None else None,
                    assignment_id=context.assignment_id if context is not None else None,
                )
            return True

        if objective.strip().casefold() == pagination_agent.OBJECTIVE.casefold():
            try:
                repair = pagination_agent.verify_case(snapshot)
                if self._expire_if_due(owner_id, run_id, deadline):
                    return True
                assessment = self._reviewer.assess(repair)
                if self._expire_if_due(owner_id, run_id, deadline):
                    return True
                with self._session_factory.begin() as session:
                    proposal = pagination_agent.save_verified(
                        session, owner_id, run_id, snapshot.revision, repair
                    )
                    save_automated_review(
                        session,
                        owner_id=owner_id,
                        run_id=run_id,
                        proposal_id=proposal.id,
                        reviewer_model=self._reviewer.model_id,
                        assessment=assessment,
                    )
            except Exception as error:
                logger.error(
                    "Controlled repair failed for run %s (%s)", run_id, type(error).__name__
                )
                if self._expire_if_due(owner_id, run_id, deadline):
                    return True
                with self._session_factory.begin() as session:
                    from sqlalchemy import select

                    from aetherforge_api.models import RunRecord
                    from aetherforge_api.run_store import append_run_event

                    active = session.scalar(
                        select(RunRecord)
                        .where(
                            RunRecord.id == run_id,
                            RunRecord.owner_id == owner_id,
                            RunRecord.status == "executing",
                        )
                        .with_for_update()
                    )
                    if active is not None:
                        active.status = "needs_investigation"
                        append_run_event(
                            session,
                            owner_id=owner_id,
                            run_id=run_id,
                            event_type="repair.verification_failed",
                            summary="The controlled repair could not be verified.",
                        )
                return True

        logger.info("Planned and inspected run %s", run_id)
        return True

    def _expire_if_due(self, owner_id: UUID, run_id: UUID, deadline: float) -> bool:
        """Discard late provider results and persist timeout if still active."""
        if self._clock() < deadline:
            return False
        with self._session_factory.begin() as session:
            expire_worker_run(session, owner_id=owner_id, run_id=run_id)
        return True


def main() -> int:
    """Run the worker continuously, or claim at most one run with ``--once``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--once",
        action="store_true",
        help="process at most one queued run and exit",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=2.0,
        help="seconds to wait between empty-queue polls",
    )
    args = parser.parse_args()
    if args.poll_seconds <= 0:
        parser.error("--poll-seconds must be greater than zero")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    worker = RunWorker(SessionLocal, build_planner(settings), reviewer=build_reviewer(settings))
    if args.once:
        worker.run_once()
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
