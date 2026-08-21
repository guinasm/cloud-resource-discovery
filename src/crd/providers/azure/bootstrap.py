"""The Azure composition root: explicit collector registration (ADR-002),
mirroring `providers/aws/bootstrap.py`.

No filesystem scanning. New collectors are added to `_COLLECTOR_FACTORIES`
by hand. Registration order is execution order.
"""

from __future__ import annotations

from collections.abc import Callable

from crd.core.contracts.collector import ResourceCollector
from crd.core.registry import CollectorRegistry
from crd.providers.azure.collectors.cosmos_db import CosmosDbAccountCollector
from crd.providers.azure.collectors.function_app import FunctionAppCollector
from crd.providers.azure.collectors.load_balancer import LoadBalancerCollector
from crd.providers.azure.collectors.network import (
    NetworkSecurityGroupCollector,
    SubnetCollector,
    VirtualNetworkCollector,
)
from crd.providers.azure.collectors.rbac import RoleAssignmentCollector, RoleDefinitionCollector
from crd.providers.azure.collectors.service_bus import (
    ServiceBusQueueCollector,
    ServiceBusTopicCollector,
)
from crd.providers.azure.collectors.sql_database import SqlDatabaseCollector
from crd.providers.azure.collectors.storage import StorageAccountCollector
from crd.providers.azure.collectors.virtual_machine import VirtualMachineCollector

_COLLECTOR_FACTORIES: list[Callable[[], ResourceCollector]] = [
    VirtualMachineCollector,
    VirtualNetworkCollector,
    SubnetCollector,
    NetworkSecurityGroupCollector,
    StorageAccountCollector,
    RoleDefinitionCollector,
    RoleAssignmentCollector,
    FunctionAppCollector,
    SqlDatabaseCollector,
    LoadBalancerCollector,
    CosmosDbAccountCollector,
    ServiceBusQueueCollector,
    ServiceBusTopicCollector,
]


def build_azure_collectors() -> list[ResourceCollector]:
    """Instantiate every registered Azure collector, in a deterministic order."""
    return [factory() for factory in _COLLECTOR_FACTORIES]


def register_azure_collectors(
    registry: CollectorRegistry, collectors: list[ResourceCollector] | None = None
) -> CollectorRegistry:
    """Register Azure collectors into `registry`.

    Pass `collectors` explicitly when the same instances must also be
    handed to `AzureDiscoveryProvider`; otherwise this builds them itself.
    """
    for collector in collectors if collectors is not None else build_azure_collectors():
        registry.register(collector)
    return registry
