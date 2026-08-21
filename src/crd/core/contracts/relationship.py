"""The `RelationshipResolver` contract.

Resolvers run after all collectors complete, over the full resource set for
the run, so they can add relationship edges that span collectors (e.g. an
EC2 instance's security groups, an RDS instance's subnet).

`context` is typed `Any`, not `CollectionContext` - see
`contracts/collector.py`'s docstring for why (same Protocol-contravariance
tradeoff, same reasoning).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from crd.core.models.resource import Resource


@runtime_checkable
class RelationshipResolver(Protocol):
    name: str

    def resolve(self, resources: list[Resource], context: Any) -> list[Resource]:
        """Return the resource list with relationship edges added."""
        ...
