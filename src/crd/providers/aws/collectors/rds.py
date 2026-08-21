"""RDS DB instance collector.

Discovers RDS instances (including Aurora cluster members) via the
`describe_db_instances` paginator. Tags come inline in the response
(`TagList`, same `{"Key": ..., "Value": ...}` shape as EC2), so no extra
per-instance call is needed - unlike Lambda/S3/DynamoDB/SQS/SNS.

`instance_class`, `engine`, and `multi_az` are captured in metadata
specifically because `CostEnricher` needs them to look up an on-demand
Price List estimate, the same way it uses EC2's `pricing_model`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import key_value_tags, provenance
from crd.providers.aws.provider import AwsCollectionContext


class RdsInstanceCollector:
    """Collects RDS DB instances as `Resource`s with `resource_type="instance"`."""

    name = "aws.rds.instance"
    service = "rds"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every RDS DB instance visible to the session's credentials."""
        client = context.session.client("rds", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("describe_db_instances")
        for page in paginator.paginate():
            for instance in page.get("DBInstances", []):
                resources.append(self._normalize(instance, context))
        return resources

    def _normalize(self, instance: Mapping[str, Any], context: AwsCollectionContext) -> Resource:
        """Map one raw `describe_db_instances` entry into a `Resource`."""
        instance_id = instance["DBInstanceIdentifier"]
        tags = key_value_tags(instance.get("TagList"))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="instance",
            resource_id=instance_id,
            name=instance_id,
            native_id=instance["DBInstanceArn"],
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "instance_class": instance.get("DBInstanceClass"),
                "engine": instance.get("Engine"),
                "engine_version": instance.get("EngineVersion"),
                "status": instance.get("DBInstanceStatus"),
                "multi_az": instance.get("MultiAZ"),
                "storage_type": instance.get("StorageType"),
                "allocated_storage_gb": instance.get("AllocatedStorage"),
                "vpc_id": instance.get("DBSubnetGroup", {}).get("VpcId"),
                "publicly_accessible": instance.get("PubliclyAccessible"),
            },
            provenance=provenance(self.name),
        )
