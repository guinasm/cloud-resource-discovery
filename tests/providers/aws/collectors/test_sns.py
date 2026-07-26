from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.sns import SnsTopicCollector
from crd.providers.aws.provider import AwsCollectionContext


def test_collect_returns_empty_list_when_no_topics(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"Topics": []}]

    assert SnsTopicCollector().collect(aws_context) == []


def test_collect_normalizes_topic_and_fetches_attributes_and_tags(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    topic_arn = "arn:aws:sns:sa-east-1:123456789012:alerts"
    client.get_paginator.return_value.paginate.return_value = [
        {"Topics": [{"TopicArn": topic_arn}]}
    ]
    client.get_topic_attributes.return_value = {
        "Attributes": {
            "DisplayName": "Alerts",
            "SubscriptionsConfirmed": "3",
            "SubscriptionsPending": "0",
        }
    }
    client.list_tags_for_resource.return_value = {"Tags": [{"Key": "env", "Value": "prod"}]}

    [resource] = SnsTopicCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "sns"
    assert resource.resource_type == "topic"
    assert resource.resource_id == "alerts"
    assert resource.name == "Alerts"
    assert resource.native_id == topic_arn
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["subscriptions_confirmed"] == "3"


def test_collect_falls_back_to_topic_name_when_no_display_name(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    topic_arn = "arn:aws:sns:sa-east-1:123456789012:alerts"
    client.get_paginator.return_value.paginate.return_value = [
        {"Topics": [{"TopicArn": topic_arn}]}
    ]
    client.get_topic_attributes.return_value = {"Attributes": {}}
    client.list_tags_for_resource.return_value = {"Tags": []}

    [resource] = SnsTopicCollector().collect(aws_context)

    assert resource.name == "alerts"


def test_collect_propagates_client_errors(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "Throttling", "Message": "slow down"}}, "ListTopics"
    )

    with pytest.raises(ClientError):
        SnsTopicCollector().collect(aws_context)
