"""Choosing which specialists a signal needs, before any of them is recruited."""

import re
from dataclasses import dataclass
from typing import Protocol

SPECIALISTS = ("risk.incident", "risk.policy", "risk.control", "risk.thirdparty")

_KEYWORDS: dict[str, frozenset[str]] = {
    "risk.incident": frozenset(
        "outage failure failed failures incident error errors latency delay delayed crash down "
        "batch spike timeout timeouts unavailable".split()
    ),
    "risk.policy": frozenset(
        "policy overdue review requirement required standard attestation retention approval "
        "approvals exception compliance signoff".split()
    ),
    "risk.control": frozenset(
        "control controls retry reconciliation monitoring alert alerts alarm check checks "
        "safeguard threshold limit".split()
    ),
    "risk.thirdparty": frozenset(
        "vendor vendors supplier suppliers provider third-party outsourced contractor "
        "subcontractor".split()
    ),
}


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    """A proposed set of specialists and where the proposal came from."""

    specialists: tuple[str, ...]
    source: str
    reason: str

    def __post_init__(self) -> None:
        if not self.specialists or not set(self.specialists) <= set(SPECIALISTS):
            raise ValueError("Routing must select known risk specialists.")
        if len(self.specialists) != len(set(self.specialists)):
            raise ValueError("Routing must not repeat a specialist.")


class TeamRouter(Protocol):
    """Anything that can propose a specialist team from approved text."""

    def route(self, signal: str, statements: tuple[str, ...]) -> RoutingDecision: ...


class KeywordRouter:
    """Transparent rule-based router: the baseline the adapter must beat."""

    def route(self, signal: str, statements: tuple[str, ...]) -> RoutingDecision:
        words = set(re.findall(r"[a-z][a-z-]+", " ".join((signal, *statements)).lower()))
        matches = {name: sorted(words & _KEYWORDS[name]) for name in SPECIALISTS}
        selected = tuple(name for name in SPECIALISTS if matches[name]) or ("risk.incident",)
        reason = "; ".join(f"{name} matched {', '.join(matches[name][:4])}" for name in selected)
        return RoutingDecision(selected, "keyword-rules-v1", reason)
