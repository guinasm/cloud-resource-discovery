"""The `ResourceCollector` contract.

Every cloud service is implemented as one independent collector satisfying
this protocol. Collectors are responsible for their own SDK calls, pagination,
and mapping raw provider responses into `Resource` instances - the engine
never inspects provider-native shapes.

`context` is typed `Any`, not `CollectionContext`, deliberately: every
concrete collector narrows it to its own provider's context subtype (e.g.
`AwsCollectionContext`, `AzureCollectionContext`), and `Protocol` method
parameters are contravariant - an implementation accepting a narrower type
than the protocol declares is not, strictly, a valid implementation of it,
even though each provider's bootstrap only ever wires its own collectors
to its own context type in practice. Making every collector formally accept
the full base `CollectionContext` (and downcast internally) was rejected as
churn for a mismatch the registry's design never actually allows to occur;
`Any` here is the same documented tradeoff as
`AzureCollectionContext.credential`.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from crd.core.models.resource import Resource


@runtime_checkable
class ResourceCollector(Protocol):
    """A plugin that discovers one resource family for one provider."""

    name: str
    """Unique registration name, e.g. 'aws.ec2.instance'."""

    service: str
    """The provider service this collector targets, e.g. 'ec2'."""

    def collect(self, context: Any) -> list[Resource]:
        """Return normalized resources. Raise on unrecoverable failure;
        the engine isolates and records the failure per collector.
        """
        ...
