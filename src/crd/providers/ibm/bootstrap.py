"""The IBM Cloud composition root: explicit collector registration (ADR-002),
mirroring `providers/aws/bootstrap.py` and `providers/azure/bootstrap.py`.

No filesystem scanning. New collectors are added to `_COLLECTOR_FACTORIES`
by hand. Registration order is execution order.
"""

from __future__ import annotations

from collections.abc import Callable

from crd.core.contracts.collector import ResourceCollector
from crd.core.registry import CollectorRegistry
from crd.providers.ibm.collectors.cloudant import CloudantInstanceCollector
from crd.providers.ibm.collectors.cos import CosInstanceCollector
from crd.providers.ibm.collectors.databases import DatabaseInstanceCollector
from crd.providers.ibm.collectors.event_streams import EventStreamsInstanceCollector
from crd.providers.ibm.collectors.iam import (
    AccessGroupCollector,
    PolicyCollector,
    ServiceIdCollector,
)
from crd.providers.ibm.collectors.load_balancer import LoadBalancerCollector
from crd.providers.ibm.collectors.network import (
    SecurityGroupCollector,
    SubnetCollector,
    VpcCollector,
)
from crd.providers.ibm.collectors.vpc_instance import VpcInstanceCollector

_COLLECTOR_FACTORIES: list[Callable[[], ResourceCollector]] = [
    VpcInstanceCollector,
    VpcCollector,
    SubnetCollector,
    SecurityGroupCollector,
    LoadBalancerCollector,
    CosInstanceCollector,
    AccessGroupCollector,
    ServiceIdCollector,
    PolicyCollector,
    DatabaseInstanceCollector,
    CloudantInstanceCollector,
    EventStreamsInstanceCollector,
]


def build_ibm_collectors() -> list[ResourceCollector]:
    """Instantiate every registered IBM Cloud collector, in a deterministic order."""
    return [factory() for factory in _COLLECTOR_FACTORIES]


def register_ibm_collectors(
    registry: CollectorRegistry, collectors: list[ResourceCollector] | None = None
) -> CollectorRegistry:
    """Register IBM Cloud collectors into `registry`.

    Pass `collectors` explicitly when the same instances must also be
    handed to `IbmDiscoveryProvider`; otherwise this builds them itself.
    """
    for collector in collectors if collectors is not None else build_ibm_collectors():
        registry.register(collector)
    return registry
