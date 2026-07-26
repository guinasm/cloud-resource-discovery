from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.dynamodb import DynamoDbTableCollector
from crd.providers.aws.provider import AwsCollectionContext


def test_collect_returns_empty_list_when_no_tables(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"TableNames": []}]

    assert DynamoDbTableCollector().collect(aws_context) == []


def test_collect_normalizes_table_and_fetches_tags(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"TableNames": ["orders"]}]
    client.describe_table.return_value = {
        "Table": {
            "TableName": "orders",
            "TableArn": "arn:aws:dynamodb:sa-east-1:123456789012:table/orders",
            "TableStatus": "ACTIVE",
            "BillingModeSummary": {"BillingMode": "PAY_PER_REQUEST"},
            "ItemCount": 42,
            "TableSizeBytes": 2048,
        }
    }
    client.list_tags_of_resource.return_value = {"Tags": [{"Key": "env", "Value": "prod"}]}

    [resource] = DynamoDbTableCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "dynamodb"
    assert resource.resource_type == "table"
    assert resource.resource_id == "orders"
    assert resource.native_id == "arn:aws:dynamodb:sa-east-1:123456789012:table/orders"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["billing_mode"] == "PAY_PER_REQUEST"
    assert resource.metadata["item_count"] == 42

    client.describe_table.assert_called_once_with(TableName="orders")


def test_collect_defaults_billing_mode_to_provisioned_when_absent(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"TableNames": ["legacy"]}]
    client.describe_table.return_value = {
        "Table": {
            "TableName": "legacy",
            "TableArn": "arn:aws:dynamodb:sa-east-1:123456789012:table/legacy",
        }
    }
    client.list_tags_of_resource.return_value = {"Tags": []}

    [resource] = DynamoDbTableCollector().collect(aws_context)

    assert resource.metadata["billing_mode"] == "PROVISIONED"


def test_collect_propagates_client_errors(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "Throttling", "Message": "slow down"}}, "ListTables"
    )

    with pytest.raises(ClientError):
        DynamoDbTableCollector().collect(aws_context)
