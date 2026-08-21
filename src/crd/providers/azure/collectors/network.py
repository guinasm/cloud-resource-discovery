"""Virtual network collectors: VNets, subnets, and NSGs - equivalent of
`aws.ec2.vpc` / `aws.ec2.subnet` / `aws.ec2.security_group`.

Grouped in one module for the same reason as AWS's `network.py`: all three
share the `NetworkManagementClient` and are tightly related primitives, but
each class is registered and executed as an independent `ResourceCollector`
plugin per ADR-002.

Azure has no subscription-wide `list_all()` for subnets the way it does for
VNets and NSGs - a `VirtualNetwork` embeds its subnets directly as
`vnet.subnets`, so `SubnetCollector` lists VNets and reads that property
rather than making a second API call per VNet.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.network import NetworkManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import provenance, require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext


class VirtualNetworkCollector:
    """Collects VNets as `Resource`s with `resource_type="virtual_network"`."""

    name = "azure.network.virtual_network"
    service = "network"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every VNet visible to the credential, across all regions."""
        client = NetworkManagementClient(context.credential, require_subscription_id(context))
        return [self._normalize(vnet, context) for vnet in client.virtual_networks.list_all()]

    def _normalize(self, vnet: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `VirtualNetwork` entry into a `Resource`."""
        address_prefixes = vnet.address_space.address_prefixes if vnet.address_space else []
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="virtual_network",
            resource_id=vnet.name,
            name=vnet.name,
            native_id=vnet.id,
            region=vnet.location,
            account=context.account,
            tags=vnet.tags or {},
            metadata={
                "address_prefixes": address_prefixes,
                "subnet_count": len(vnet.subnets or []),
                "provisioning_state": vnet.provisioning_state,
            },
            provenance=provenance(self.name),
        )


class SubnetCollector:
    """Collects subnets as `Resource`s with `resource_type="subnet"`."""

    name = "azure.network.subnet"
    service = "network"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every subnet embedded in every VNet visible to the credential."""
        client = NetworkManagementClient(context.credential, require_subscription_id(context))
        resources: list[Resource] = []
        for vnet in client.virtual_networks.list_all():
            for subnet in vnet.subnets or []:
                resources.append(self._normalize(subnet, vnet, context))
        return resources

    def _normalize(self, subnet: Any, vnet: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `Subnet` entry (nested in its VNet) into a `Resource`."""
        nsg_id = subnet.network_security_group.id if subnet.network_security_group else None
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="subnet",
            resource_id=subnet.name,
            name=subnet.name,
            native_id=subnet.id,
            # Subnets have no location of their own - they inherit their VNet's.
            region=vnet.location,
            account=context.account,
            tags={},  # Subnets are not independently taggable in ARM.
            metadata={
                "virtual_network_name": vnet.name,
                "address_prefix": subnet.address_prefix,
                "network_security_group_id": nsg_id,
                "provisioning_state": subnet.provisioning_state,
            },
            provenance=provenance(self.name),
        )


class NetworkSecurityGroupCollector:
    """Collects NSGs as `Resource`s with `resource_type="network_security_group"`."""

    name = "azure.network.security_group"
    service = "network"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every NSG visible to the credential, across all regions."""
        client = NetworkManagementClient(context.credential, require_subscription_id(context))
        return [self._normalize(nsg, context) for nsg in client.network_security_groups.list_all()]

    def _normalize(self, nsg: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `NetworkSecurityGroup` entry into a `Resource`."""
        rules = nsg.security_rules or []
        inbound = [r for r in rules if r.direction == "Inbound"]
        outbound = [r for r in rules if r.direction == "Outbound"]
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="network_security_group",
            resource_id=nsg.name,
            name=nsg.name,
            native_id=nsg.id,
            region=nsg.location,
            account=context.account,
            tags=nsg.tags or {},
            metadata={
                "inbound_rule_count": len(inbound),
                "outbound_rule_count": len(outbound),
                "default_rule_count": len(nsg.default_security_rules or []),
                "provisioning_state": nsg.provisioning_state,
            },
            provenance=provenance(self.name),
        )
