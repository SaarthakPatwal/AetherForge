"""Bundled data and the published cards of every agent this build can execute."""

from pathlib import Path

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.repair.cases import RepairCase, load_repair_cases
from aetherforge_core.repair.local import load_local_cases
from aetherforge_core.risk.agents import risk_agents
from aetherforge_core.risk.catalog import RiskCase, load_cases
from aetherforge_core.swarm.contracts import ModelReply
from pydantic import BaseModel

from aetherforge_api.question_agents import published_question_cards
from aetherforge_api.repair_agents import RepairWorkspace, local_verifier, repair_agents
from aetherforge_api.repository_inspection import RepositorySnapshot
from aetherforge_api.settings import settings

ROOT = Path(__file__).resolve().parents[4]
RISK_CASES = ROOT / "evaluation" / "risk_cases.json"


def bundled_risk_cases() -> tuple[RiskCase, ...]:
    return load_cases(RISK_CASES)


def local_catalog(configured: Path | None) -> Path | None:
    """Resolve the operator's case file against the repository folder."""
    return None if configured is None else ROOT / configured


def approved_repair_cases() -> tuple[RepairCase, ...]:
    """Bundled cases, followed by any the operator registered for local projects."""
    # Local projects are the operator's own files, so other accounts must never reach them.
    single = settings.auth_mode == "single"
    catalog = local_catalog(settings.local_cases_file) if single else None
    return load_repair_cases(ROOT) + (load_local_cases(catalog) if catalog else ())


class _Unbound:
    """Stands in for a model so cards can be listed without configuring one."""

    model_id = "unbound"
    is_local = True
    may_receive_source = False

    def complete[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], max_tokens: int, variation: int = 0
    ) -> ModelReply[T]:
        raise RuntimeError("This model only describes agent cards.")


def _never_inspect() -> RepositorySnapshot:
    raise RuntimeError("This workspace only describes agent cards.")


def published_cards() -> tuple[AgentCard, ...]:
    """Derive cards from executable agents, so the registry cannot list fictional ones."""
    workspace = RepairWorkspace(ROOT, None, _never_inspect, local_verifier(ROOT))
    agents = (
        *repair_agents(workspace, _Unbound()),
        *risk_agents(bundled_risk_cases()[0], _Unbound()),
    )
    return (*(agent.card for agent in agents), *published_question_cards())
