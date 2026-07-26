"""The `DiscoveryProvider` contract.

A provider is a cloud-specific composition unit: it knows how to build a
`CollectionContext` (with its own session/credentials) and which collectors
belong to it. The engine and application service depend only on this
contract, never on a concrete provider such as AWS.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from crd.core.contracts.collector import ResourceCollector
from crd.core.models.context import CollectionContext


@runtime_checkable
class DiscoveryProvider(Protocol):
    name: str
    """Stable lower-case provider identifier, e.g. 'aws'."""

    def build_context(
        self, *, run_id: str, region: str | None, account: str | None
    ) -> CollectionContext:
        """Build the provider-specific execution context for a run."""
        ...

    def build_collectors(self) -> list[ResourceCollector]:
        """Return the collectors this provider registers, in a deterministic order."""
        ...
