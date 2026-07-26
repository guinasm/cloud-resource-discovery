"""SNS topic collector.

`list_topics` only returns topic ARNs, so each topic needs a
`get_topic_attributes` call for its configuration plus a
`list_tags_for_resource` call for its tags (SNS tags use the same
`{"Key": ..., "Value": ...}` list shape as EC2/RDS/IAM).

SNS billing is purely usage-based (per notification, beyond the free tier),
with no fixed per-topic rate, so `CostEnricher` only attempts actual spend
via Cost Explorer for this resource type.
"""

from __future__ import annotations

from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import key_value_tags, provenance
from crd.providers.aws.provider import AwsCollectionContext


class SnsTopicCollector:
    """Collects SNS topics as `Resource`s with `resource_type="topic"`."""

    name = "aws.sns.topic"
    service = "sns"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every SNS topic visible to the session's credentials."""
        client = context.session.client("sns", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("list_topics")
        for page in paginator.paginate():
            for topic in page.get("Topics", []):
                resources.append(self._normalize(topic["TopicArn"], client, context))
        return resources

    def _normalize(
        self, topic_arn: str, client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Fetch a topic's attributes and tags, and map them into a `Resource`."""
        attributes = client.get_topic_attributes(TopicArn=topic_arn).get("Attributes", {})
        tags = key_value_tags(
            client.list_tags_for_resource(ResourceArn=topic_arn).get("Tags", [])
        )
        topic_name = topic_arn.rsplit(":", 1)[-1]
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="topic",
            resource_id=topic_name,
            name=attributes.get("DisplayName") or topic_name,
            native_id=topic_arn,
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "fifo_topic": attributes.get("FifoTopic") == "true",
                "subscriptions_confirmed": attributes.get("SubscriptionsConfirmed"),
                "subscriptions_pending": attributes.get("SubscriptionsPending"),
            },
            provenance=provenance(self.name),
        )
