"""DynamoDB table collector.

`list_tables` only returns table names, so each table needs a
`describe_table` call for its details plus a `list_tags_of_resource` call
for its tags - two extra calls per table, similar in shape to S3's
per-bucket enrichment.

DynamoDB billing depends on capacity mode (on-demand request pricing vs.
provisioned RCU/WCU-hour pricing) and actual usage, not a fixed per-table
rate, so `CostEnricher` only attempts actual spend via Cost Explorer for
this resource type.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import provenance
from crd.providers.aws.provider import AwsCollectionContext


class DynamoDbTableCollector:
    """Collects DynamoDB tables as `Resource`s with `resource_type="table"`."""

    name = "aws.dynamodb.table"
    service = "dynamodb"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every DynamoDB table visible to the session's credentials."""
        client = context.session.client("dynamodb", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("list_tables")
        for page in paginator.paginate():
            for table_name in page.get("TableNames", []):
                table = client.describe_table(TableName=table_name)["Table"]
                resources.append(self._normalize(table, client, context))
        return resources

    def _normalize(
        self, table: Mapping[str, Any], client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Map one raw `describe_table` entry into a `Resource`, fetching its tags."""
        table_arn = table["TableArn"]
        table_name = table["TableName"]
        tags = {
            tag["Key"]: tag["Value"]
            for tag in client.list_tags_of_resource(ResourceArn=table_arn).get("Tags", [])
        }
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="table",
            resource_id=table_name,
            name=table_name,
            native_id=table_arn,
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "status": table.get("TableStatus"),
                "billing_mode": table.get("BillingModeSummary", {}).get(
                    "BillingMode", "PROVISIONED"
                ),
                "item_count": table.get("ItemCount"),
                "table_size_bytes": table.get("TableSizeBytes"),
            },
            provenance=provenance(self.name),
        )
