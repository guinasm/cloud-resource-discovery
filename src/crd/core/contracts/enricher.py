"""The `ResourceEnricher` contract.

Enrichers add optional derived data to resources after relationships are
resolved - for example cost, utilization, or compliance status in later
phases. No enrichers are implemented yet; this is an extension point.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from crd.core.models.context import CollectionContext
from crd.core.models.resource import Resource


@runtime_checkable
class ResourceEnricher(Protocol):
    name: str

    def enrich(self, resources: list[Resource], context: CollectionContext) -> list[Resource]:
        """Return the resource list with enrichment data added."""
        ...
