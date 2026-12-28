"""Bundled data and the published cards of every agent this build can execute."""

from pathlib import Path

from aetherforge_core.domain.agent_card import AgentCard
from aetherforge_core.repair.cases import RepairCase, load_repair_cases
from aetherforge_core.risk.agents import risk_agents
from aetherforge_core.risk.catalog import RiskCase, load_cases
from aetherforge_core.swarm.contracts import ModelReply
from pydantic import BaseModel

from aetherforge_api.repair_agents import RepairWorkspace, local_verifier, repair_agents
from aetherforge_api.repository_inspection import RepositorySnapshot

ROOT = Path(__file__).resolve().parents[4]
RISK_CASES = ROOT / "evaluation" / "risk_cases.json"


def bundled_risk_cases() -> tuple[RiskCase, ...]:
    return load_cases(RISK_CASES)


def approved_repair_cases() -> tuple[RepairCase, ...]:
    return load_repair_cases(ROOT)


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
    return tuple(agent.card for agent in agents)
