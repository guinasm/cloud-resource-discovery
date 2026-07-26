from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.sqs import SqsQueueCollector
from crd.providers.aws.provider import AwsCollectionContext


def test_collect_returns_empty_list_when_no_queues(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"QueueUrls": []}]

    assert SqsQueueCollector().collect(aws_context) == []


def test_collect_normalizes_queue_and_fetches_attributes_and_tags(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    queue_url = "https://sqs.sa-east-1.amazonaws.com/123456789012/orders"
    client.get_paginator.return_value.paginate.return_value = [{"QueueUrls": [queue_url]}]
    client.get_queue_attributes.return_value = {
        "Attributes": {
            "QueueArn": "arn:aws:sqs:sa-east-1:123456789012:orders",
            "FifoQueue": "false",
            "VisibilityTimeout": "30",
            "MessageRetentionPeriod": "345600",
            "ApproximateNumberOfMessages": "0",
        }
    }
    client.list_queue_tags.return_value = {"Tags": {"env": "prod"}}

    [resource] = SqsQueueCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "sqs"
    assert resource.resource_type == "queue"
    assert resource.resource_id == "orders"
    assert resource.native_id == "arn:aws:sqs:sa-east-1:123456789012:orders"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["fifo_queue"] is False
    assert resource.metadata["visibility_timeout_seconds"] == "30"

    client.get_queue_attributes.assert_called_once_with(
        QueueUrl=queue_url, AttributeNames=["All"]
    )


def test_collect_propagates_client_errors(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "Throttling", "Message": "slow down"}}, "ListQueues"
    )

    with pytest.raises(ClientError):
        SqsQueueCollector().collect(aws_context)
