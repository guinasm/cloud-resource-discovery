"""The discovery pipeline: collect -> resolve relationships -> enrich -> export.

Collector failures are isolated: one collector raising does not abort the
run. The failure is recorded as a `CollectorOutcome(status="error")` and the
engine continues with the remaining collectors, per docs/ARCHITECTURE.md.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from crd.core.contracts.enricher import ResourceEnricher
from crd.core.contracts.exporter import Exporter
from crd.core.contracts.relationship import RelationshipResolver
from crd.core.models.context import CollectionContext
from crd.core.models.resource import Resource
from crd.core.models.run import CollectorOutcome, DiscoveryRequest, RunResult
from crd.core.registry import CollectorRegistry


class DiscoveryEngine:
    """Orchestrates one discovery run against a configured registry."""

    def __init__(
        self,
        registry: CollectorRegistry,
        resolvers: list[RelationshipResolver] | None = None,
        enrichers: list[ResourceEnricher] | None = None,
        exporters: list[Exporter] | None = None,
    ) -> None:
        self._registry = registry
        self._resolvers = resolvers or []
        self._enrichers = enrichers or []
        self._exporters = exporters or []

    def run(self, request: DiscoveryRequest, context: CollectionContext) -> RunResult:
        started_at = datetime.now(UTC)
        resources: list[Resource] = []
        outcomes: list[CollectorOutcome] = []

        for collector in self._registry.list(request.collectors):
            outcome, collected = self._run_collector(collector.name, collector.collect, context)
            outcomes.append(outcome)
            resources.extend(collected)

        for resolver in self._resolvers:
            resources = resolver.resolve(resources, context)

        for enricher in self._enrichers:
            resources = enricher.enrich(resources, context)

        result = RunResult(
            run_id=context.run_id,
            provider=request.provider,
            started_at=started_at,
            completed_at=datetime.now(UTC),
            resources=resources,
            outcomes=outcomes,
        )

        for exporter in self._exporters:
            exporter.export(result)

        return result

    @staticmethod
    def _run_collector(
        name: str,
        collect: Callable[[CollectionContext], list[Resource]],
        context: CollectionContext,
    ) -> tuple[CollectorOutcome, list[Resource]]:
        start = time.perf_counter()
        try:
            collected = collect(context)
        except Exception as exc:  # noqa: BLE001 - isolate any collector failure
            duration_ms = (time.perf_counter() - start) * 1000
            return (
                CollectorOutcome(
                    collector=name,
                    status="error",
                    resource_count=0,
                    error=str(exc),
                    duration_ms=duration_ms,
                ),
                [],
            )
        duration_ms = (time.perf_counter() - start) * 1000
        return (
            CollectorOutcome(
                collector=name,
                status="success",
                resource_count=len(collected),
                duration_ms=duration_ms,
            ),
            collected,
        )


def new_run_id() -> str:
    return uuid.uuid4().hex
