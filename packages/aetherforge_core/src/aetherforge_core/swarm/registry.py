"""Capability discovery and explainable ranking over executable agents."""

from collections.abc import Callable, Iterable

from aetherforge_core.domain.agent_card import AgentCard, ExecutionMode
from aetherforge_core.swarm.contracts import Selection, SwarmAgent

# Share of an agent's earlier assignments that completed, from 0.0 to 1.0.
ReliabilitySource = Callable[[AgentCard], float | None]


def no_history(card: AgentCard) -> None:
    """Treat every agent alike when no history is available."""
    del card


class SwarmRegistry:
    """Finds agents by published capability; it never hard-codes who does what.

    ``is_available`` lets the database registry veto an agent that has been
    deactivated or marked unavailable since the worker process started.
    """

    def __init__(
        self,
        agents: Iterable[SwarmAgent],
        *,
        reliability: ReliabilitySource = no_history,
        is_available: Callable[[AgentCard], bool] = lambda card: True,
    ) -> None:
        self._agents = tuple(agents)
        self._reliability = reliability
        self._is_available = is_available
        ids = [agent.card.id for agent in self._agents]
        if len(ids) != len(set(ids)):
            raise ValueError("Registered agents must have unique IDs.")

    def discover(self, capabilities: tuple[str, ...]) -> tuple[Selection, ...]:
        """Rank available agents that publish every requested capability."""
        ranked = [
            self._score(agent, capabilities)
            for agent in self._agents
            if set(capabilities) <= set(agent.card.capabilities) and self._is_available(agent.card)
        ]
        return tuple(sorted(ranked, key=lambda item: (-item.score, item.agent.card.name)))

    def _score(self, agent: SwarmAgent, capabilities: tuple[str, ...]) -> Selection:
        card = agent.card
        specificity = len(capabilities) / len(card.capabilities)
        reasoning = 1.0 if card.execution_mode is ExecutionMode.MODEL else 0.0
        record = self._reliability(card)
        # An agent without a record scores in the middle instead of first or last.
        reliability = 0.5 if record is None else min(1.0, max(0.0, record))
        history = "no track record yet" if record is None else f"past completion {record:.0%}"
        score = round(0.4 * specificity + 0.3 * reasoning + 0.3 * reliability, 3)
        return Selection(
            agent=agent,
            score=score,
            reason=(
                f"covers {', '.join(capabilities)}; specialization {specificity:.0%}, "
                f"{card.execution_mode.value}-backed, {history}, "
                f"score {score:.2f}"
            ),
        )
