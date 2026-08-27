"""IBM VPC network collectors: VPCs, subnets, and security groups -
equivalent of `aws.ec2.vpc` / `aws.ec2.subnet` / `aws.ec2.security_group`
and `azure.network.virtual_network` / `.subnet` / `.security_group`.

Grouped in one module for the same reason as AWS's `network.py` and Azure's
`network.py`: all three share the same `VpcV1` client and are tightly
related network primitives, but each class is registered and executed as an
independent `ResourceCollector` plugin per ADR-002.

Unlike Azure (whose `VirtualNetwork.subnets` embeds each VNet's subnets, so
`SubnetCollector` needs no second API call), IBM's `list_subnets` is its own
top-level, already-flat listing across the whole region - closer to AWS's
`describe_subnets` shape than Azure's nested one.
"""

from __future__ import annotations

from typing import Any

from ibm_vpc.vpc_v1 import SecurityGroupsPager, SubnetsPager, VpcsPager

from crd.core.models.resource import Resource
from crd.providers.ibm.collectors._util import build_vpc_client, provenance
from crd.providers.ibm.provider import IbmCollectionContext


class VpcCollector:
    """Collects VPCs as `Resource`s with `resource_type="vpc"`."""

    name = "ibm.vpc.vpc"
    service = "vpc"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every VPC in `context.region`."""
        client = build_vpc_client(context)
        pager = VpcsPager(client=client)
        return [self._normalize(vpc, context) for vpc in pager.get_all()]

    def _normalize(self, vpc: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_vpcs` entry into a `Resource`."""
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="vpc",
            resource_id=vpc["id"],
            name=vpc.get("name"),
            native_id=vpc["crn"],
            region=context.region,
            account=context.account,
            tags={},  # Best-effort - see TODO.md.
            metadata={
                "status": vpc.get("status"),
                "classic_access": vpc.get("classic_access"),
                "resource_group_id": (vpc.get("resource_group") or {}).get("id"),
            },
            provenance=provenance(self.name),
        )


class SubnetCollector:
    """Collects subnets as `Resource`s with `resource_type="subnet"`."""

    name = "ibm.vpc.subnet"
    service = "vpc"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every subnet in `context.region`."""
        client = build_vpc_client(context)
        pager = SubnetsPager(client=client)
        return [self._normalize(subnet, context) for subnet in pager.get_all()]

    def _normalize(self, subnet: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_subnets` entry into a `Resource`."""
        vpc_ref = subnet.get("vpc") or {}
        zone_ref = subnet.get("zone") or {}
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="subnet",
            resource_id=subnet["id"],
            name=subnet.get("name"),
            native_id=subnet["crn"],
            region=context.region,
            account=context.account,
            tags={},  # Best-effort - see TODO.md.
            metadata={
                "status": subnet.get("status"),
                "vpc_id": vpc_ref.get("id"),
                "vpc_name": vpc_ref.get("name"),
                "zone": zone_ref.get("name"),
                "ipv4_cidr_block": subnet.get("ipv4_cidr_block"),
                "available_ipv4_address_count": subnet.get("available_ipv4_address_count"),
                "total_ipv4_address_count": subnet.get("total_ipv4_address_count"),
                "resource_group_id": (subnet.get("resource_group") or {}).get("id"),
            },
            provenance=provenance(self.name),
        )


class SecurityGroupCollector:
    """Collects security groups as `Resource`s with `resource_type="security_group"`."""

    name = "ibm.vpc.security_group"
    service = "vpc"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every security group in `context.region`."""
        client = build_vpc_client(context)
        pager = SecurityGroupsPager(client=client)
        return [self._normalize(group, context) for group in pager.get_all()]

    def _normalize(self, group: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_security_groups` entry into a `Resource`."""
        vpc_ref = group.get("vpc") or {}
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="security_group",
            resource_id=group["id"],
            name=group.get("name"),
            native_id=group["crn"],
            region=context.region,
            account=context.account,
            tags={},  # Best-effort - see TODO.md.
            metadata={
                "vpc_id": vpc_ref.get("id"),
                "vpc_name": vpc_ref.get("name"),
                "rule_count": len(group.get("rules") or []),
                "target_count": len(group.get("targets") or []),
                "resource_group_id": (group.get("resource_group") or {}).get("id"),
            },
            provenance=provenance(self.name),
        )
