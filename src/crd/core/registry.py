"""Explicit collector registration. No filesystem/plugin auto-discovery -
providers register their collectors by hand at bootstrap (see ADR-002).
"""

from __future__ import annotations

from crd.core.contracts.collector import ResourceCollector
from crd.core.errors import CollectorNotFoundError, DuplicateCollectorError


class CollectorRegistry:
    """Holds the collectors available for a discovery run, in registration order."""

    def __init__(self) -> None:
        self._collectors: dict[str, ResourceCollector] = {}

    def register(self, collector: ResourceCollector) -> None:
        if collector.name in self._collectors:
            raise DuplicateCollectorError(collector.name)
        self._collectors[collector.name] = collector

    def get(self, name: str) -> ResourceCollector:
        try:
            return self._collectors[name]
        except KeyError:
            raise CollectorNotFoundError(name) from None

    def list(self, names: list[str] | None = None) -> list[ResourceCollector]:
        """Return registered collectors in deterministic registration order.

        `names=None` returns every registered collector. An explicit list
        preserves registration order, not the order given in `names`.
        """
        if names is None:
            return list(self._collectors.values())
        selected = set(names)
        return [c for name, c in self._collectors.items() if name in selected]

    def __len__(self) -> int:
        return len(self._collectors)
