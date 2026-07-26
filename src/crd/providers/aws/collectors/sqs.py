"""SQS queue collector.

`list_queues` only returns queue URLs, so each queue needs a
`get_queue_attributes(AttributeNames=["All"])` call for its ARN and
configuration, plus a `list_queue_tags` call for its tags.

SQS billing is purely usage-based (per request, beyond the free tier), with
no fixed per-queue rate, so `CostEnricher` only attempts actual spend via
Cost Explorer for this resource type.
"""

from __future__ import annotations

from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import provenance
from crd.providers.aws.provider import AwsCollectionContext


class SqsQueueCollector:
    """Collects SQS queues as `Resource`s with `resource_type="queue"`."""

    name = "aws.sqs.queue"
    service = "sqs"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every SQS queue visible to the session's credentials."""
        client = context.session.client("sqs", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("list_queues")
        for page in paginator.paginate():
            for queue_url in page.get("QueueUrls", []):
                resources.append(self._normalize(queue_url, client, context))
        return resources

    def _normalize(
        self, queue_url: str, client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Fetch a queue's attributes and tags, and map them into a `Resource`."""
        attributes = client.get_queue_attributes(
            QueueUrl=queue_url, AttributeNames=["All"]
        ).get("Attributes", {})
        tags = client.list_queue_tags(QueueUrl=queue_url).get("Tags", {})
        queue_arn = attributes["QueueArn"]
        queue_name = queue_arn.rsplit(":", 1)[-1]
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="queue",
            resource_id=queue_name,
            name=queue_name,
            native_id=queue_arn,
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "fifo_queue": attributes.get("FifoQueue") == "true",
                "visibility_timeout_seconds": attributes.get("VisibilityTimeout"),
                "message_retention_period_seconds": attributes.get("MessageRetentionPeriod"),
                "approximate_number_of_messages": attributes.get("ApproximateNumberOfMessages"),
            },
            provenance=provenance(self.name),
        )
