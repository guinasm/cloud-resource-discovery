"""The `ResourceCollector` contract.

Every cloud service is implemented as one independent collector satisfying
this protocol. Collectors are responsible for their own SDK calls, pagination,
and mapping raw provider responses into `Resource` instances - the engine
never inspects provider-native shapes.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from crd.core.models.context import CollectionContext
from crd.core.models.resource import Resource


@runtime_checkable
class ResourceCollector(Protocol):
    """A plugin that discovers one resource family for one provider."""

    name: str
    """Unique registration name, e.g. 'aws.ec2.instance'."""

    service: str
    """The provider service this collector targets, e.g. 'ec2'."""

    def collect(self, context: CollectionContext) -> list[Resource]:
        """Return normalized resources. Raise on unrecoverable failure;
        the engine isolates and records the failure per collector.
        """
        ...
