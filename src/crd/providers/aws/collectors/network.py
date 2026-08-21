"""VPC network collectors: VPCs, subnets, and security groups.

Grouped in one module because all three share the same `ec2` client and are
tightly related network primitives, but each class is registered and
executed as an independent `ResourceCollector` plugin per ADR-002 - none of
them depends on the others, and a failure in one does not affect the rest.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import key_value_tags, provenance
from crd.providers.aws.provider import AwsCollectionContext


class VpcCollector:
    """Collects VPCs as `Resource`s with `resource_type="vpc"`."""

    name = "aws.ec2.vpc"
    service = "ec2"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every VPC visible to the session's credentials."""
        client = context.session.client("ec2", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("describe_vpcs")
        for page in paginator.paginate():
            for vpc in page.get("Vpcs", []):
                resources.append(self._normalize(vpc, context))
        return resources

    def _normalize(self, vpc: Mapping[str, Any], context: AwsCollectionContext) -> Resource:
        """Map one raw `describe_vpcs` entry into a `Resource`."""
        vpc_id = vpc["VpcId"]
        tags = key_value_tags(vpc.get("Tags"))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="vpc",
            resource_id=vpc_id,
            name=tags.get("Name"),
            native_id=f"arn:aws:ec2:{context.region}:{context.account}:vpc/{vpc_id}",
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "cidr_block": vpc.get("CidrBlock"),
                "is_default": vpc.get("IsDefault"),
                "state": vpc.get("State"),
            },
            provenance=provenance(self.name),
        )


class SubnetCollector:
    """Collects subnets as `Resource`s with `resource_type="subnet"`."""

    name = "aws.ec2.subnet"
    service = "ec2"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every subnet visible to the session's credentials."""
        client = context.session.client("ec2", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("describe_subnets")
        for page in paginator.paginate():
            for subnet in page.get("Subnets", []):
                resources.append(self._normalize(subnet, context))
        return resources

    def _normalize(self, subnet: Mapping[str, Any], context: AwsCollectionContext) -> Resource:
        """Map one raw `describe_subnets` entry into a `Resource`."""
        subnet_id = subnet["SubnetId"]
        tags = key_value_tags(subnet.get("Tags"))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="subnet",
            resource_id=subnet_id,
            name=tags.get("Name"),
            native_id=f"arn:aws:ec2:{context.region}:{context.account}:subnet/{subnet_id}",
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "vpc_id": subnet.get("VpcId"),
                "cidr_block": subnet.get("CidrBlock"),
                "availability_zone": subnet.get("AvailabilityZone"),
                "available_ip_address_count": subnet.get("AvailableIpAddressCount"),
                "map_public_ip_on_launch": subnet.get("MapPublicIpOnLaunch"),
            },
            provenance=provenance(self.name),
        )


class SecurityGroupCollector:
    """Collects security groups as `Resource`s with `resource_type="security_group"`."""

    name = "aws.ec2.security_group"
    service = "ec2"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every security group visible to the session's credentials."""
        client = context.session.client("ec2", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("describe_security_groups")
        for page in paginator.paginate():
            for group in page.get("SecurityGroups", []):
                resources.append(self._normalize(group, context))
        return resources

    def _normalize(self, group: Mapping[str, Any], context: AwsCollectionContext) -> Resource:
        """Map one raw `describe_security_groups` entry into a `Resource`."""
        group_id = group["GroupId"]
        tags = key_value_tags(group.get("Tags"))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="security_group",
            resource_id=group_id,
            name=group.get("GroupName"),
            native_id=f"arn:aws:ec2:{context.region}:{context.account}:security-group/{group_id}",
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "vpc_id": group.get("VpcId"),
                "description": group.get("Description"),
                "inbound_rule_count": len(group.get("IpPermissions", [])),
                "outbound_rule_count": len(group.get("IpPermissionsEgress", [])),
            },
            provenance=provenance(self.name),
        )
