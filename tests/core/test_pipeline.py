from __future__ import annotations

from crd.core.exporters import InMemoryExporter
from crd.core.models.context import CollectionContext
from crd.core.models.resource import Relationship, Resource
from crd.core.models.run import DiscoveryRequest
from crd.core.pipeline import DiscoveryEngine
from crd.core.registry import CollectorRegistry
from tests.conftest import make_resource


class FakeCollector:
    def __init__(self, name: str, resources: list[Resource] | None = None) -> None:
        self.name = name
        self.service = "fake"
        self._resources = resources or []

    def collect(self, context: CollectionContext) -> list[Resource]:
        return self._resources


class FailingCollector:
    def __init__(self, name: str) -> None:
        self.name = name
        self.service = "fake"

    def collect(self, context: CollectionContext) -> list[Resource]:
        raise RuntimeError("boom")


class FakeResolver:
    def resolve(self, resources: list[Resource], context: CollectionContext) -> list[Resource]:
        tag = Relationship(type="tagged", target_resource_id="x")
        return [r.model_copy(update={"relationships": [tag]}) for r in resources]


class FakeEnricher:
    def enrich(self, resources: list[Resource], context: CollectionContext) -> list[Resource]:
        return [
            r.model_copy(update={"metadata": {**r.metadata, "enriched": True}}) for r in resources
        ]


def _request() -> DiscoveryRequest:
    return DiscoveryRequest(provider="aws")


def test_run_aggregates_resources_from_all_collectors(context: CollectionContext) -> None:
    registry = CollectorRegistry()
    registry.register(FakeCollector("a", [make_resource("a-1")]))
    registry.register(FakeCollector("b", [make_resource("b-1")]))
    engine = DiscoveryEngine(registry)

    result = engine.run(_request(), context)

    assert {r.resource_id for r in result.resources} == {"a-1", "b-1"}
    assert all(outcome.status == "success" for outcome in result.outcomes)


def test_run_isolates_a_failing_collector(context: CollectionContext) -> None:
    registry = CollectorRegistry()
    registry.register(FakeCollector("good", [make_resource("good-1")]))
    registry.register(FailingCollector("bad"))
    engine = DiscoveryEngine(registry)

    result = engine.run(_request(), context)

    assert [r.resource_id for r in result.resources] == ["good-1"]
    outcomes_by_name = {o.collector: o for o in result.outcomes}
    assert outcomes_by_name["good"].status == "success"
    assert outcomes_by_name["bad"].status == "error"
    assert outcomes_by_name["bad"].error == "boom"


def test_run_applies_resolvers_and_enrichers_in_order(context: CollectionContext) -> None:
    registry = CollectorRegistry()
    registry.register(FakeCollector("a", [make_resource("a-1")]))
    engine = DiscoveryEngine(registry, resolvers=[FakeResolver()], enrichers=[FakeEnricher()])

    result = engine.run(_request(), context)

    resource = result.resources[0]
    assert resource.relationships[0].type == "tagged"
    assert resource.metadata["enriched"] is True


def test_run_exports_the_result_to_every_configured_exporter(context: CollectionContext) -> None:
    registry = CollectorRegistry()
    registry.register(FakeCollector("a", [make_resource("a-1")]))
    exporter = InMemoryExporter()
    engine = DiscoveryEngine(registry, exporters=[exporter])

    result = engine.run(_request(), context)

    assert exporter.results == [result]


def test_run_result_run_id_matches_context(context: CollectionContext) -> None:
    registry = CollectorRegistry()
    engine = DiscoveryEngine(registry)

    result = engine.run(_request(), context)

    assert result.run_id == context.run_id
    assert result.provider == "aws"
