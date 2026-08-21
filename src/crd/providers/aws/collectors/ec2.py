"""EC2 instance collector.

Discovers EC2 instances via the `describe_instances` paginator and
normalizes each into the unified `Resource` model. Follows the pattern in
docs/CONTRIBUTING.md "Adding an AWS collector": boto3 calls, pagination, and
response mapping are isolated in this module.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import key_value_tags, provenance
from crd.providers.aws.provider import AwsCollectionContext


class Ec2InstanceCollector:
    """Collects EC2 instances as `Resource`s with `resource_type="instance"`."""

    name = "aws.ec2.instance"
    service = "ec2"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every EC2 instance visible to the session's credentials.

        Iterates every reservation/instance page; raises on the first
        unrecoverable client error so the engine can record and isolate it.
        """
        client = context.session.client("ec2", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("describe_instances")
        for page in paginator.paginate():
            for reservation in page.get("Reservations", []):
                for instance in reservation.get("Instances", []):
                    resources.append(self._normalize(instance, context))
        return resources

    def _normalize(self, instance: Mapping[str, Any], context: AwsCollectionContext) -> Resource:
        """Map one raw `describe_instances` entry into a `Resource`."""
        instance_id = instance["InstanceId"]
        tags = key_value_tags(instance.get("Tags"))
        security_group_ids = [sg["GroupId"] for sg in instance.get("SecurityGroups", [])]
        pricing_model = "spot" if instance.get("InstanceLifecycle") == "spot" else "on-demand"
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="instance",
            resource_id=instance_id,
            name=tags.get("Name"),
            native_id=f"arn:aws:ec2:{context.region}:{context.account}:instance/{instance_id}",
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "instance_type": instance.get("InstanceType"),
                "state": instance.get("State", {}).get("Name"),
                "vpc_id": instance.get("VpcId"),
                "subnet_id": instance.get("SubnetId"),
                "private_ip_address": instance.get("PrivateIpAddress"),
                "public_ip_address": instance.get("PublicIpAddress"),
                "security_group_ids": security_group_ids,
                "availability_zone": instance.get("Placement", {}).get("AvailabilityZone"),
                "pricing_model": pricing_model,
            },
            provenance=provenance(self.name),
        )
