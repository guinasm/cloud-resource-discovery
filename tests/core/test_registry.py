from __future__ import annotations

import pytest

from crd.core.errors import CollectorNotFoundError, DuplicateCollectorError
from crd.core.models.context import CollectionContext
from crd.core.models.resource import Resource
from crd.core.registry import CollectorRegistry


class FakeCollector:
    def __init__(self, name: str, service: str = "fake") -> None:
        self.name = name
        self.service = service

    def collect(self, context: CollectionContext) -> list[Resource]:
        return []


def test_register_and_get_returns_the_same_collector() -> None:
    registry = CollectorRegistry()
    collector = FakeCollector("aws.ec2.instance")

    registry.register(collector)

    assert registry.get("aws.ec2.instance") is collector


def test_register_duplicate_name_raises() -> None:
    registry = CollectorRegistry()
    registry.register(FakeCollector("dup"))

    with pytest.raises(DuplicateCollectorError):
        registry.register(FakeCollector("dup"))


def test_get_unknown_name_raises() -> None:
    registry = CollectorRegistry()

    with pytest.raises(CollectorNotFoundError):
        registry.get("missing")


def test_list_with_no_filter_returns_all_in_registration_order() -> None:
    registry = CollectorRegistry()
    first, second = FakeCollector("first"), FakeCollector("second")
    registry.register(first)
    registry.register(second)

    assert registry.list() == [first, second]


def test_list_with_names_filters_and_preserves_registration_order() -> None:
    registry = CollectorRegistry()
    first, second, third = FakeCollector("first"), FakeCollector("second"), FakeCollector("third")
    for collector in (first, second, third):
        registry.register(collector)

    assert registry.list(["third", "first"]) == [first, third]


def test_len_reflects_registered_count() -> None:
    registry = CollectorRegistry()
    registry.register(FakeCollector("a"))
    registry.register(FakeCollector("b"))

    assert len(registry) == 2
