"""The `ResourceEnricher` contract.

Enrichers add optional derived data to resources after relationships are
resolved - for example cost, utilization, or compliance status. `CostEnricher`
(AWS) and `AzureCostEnricher` (Azure) are the implementations today.

`context` is typed `Any`, not `CollectionContext` - see
`contracts/collector.py`'s docstring for why (same Protocol-contravariance
tradeoff, same reasoning).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from crd.core.models.resource import Resource


@runtime_checkable
class ResourceEnricher(Protocol):
    name: str

    def enrich(self, resources: list[Resource], context: Any) -> list[Resource]:
        """Return the resource list with enrichment data added."""
        ...
