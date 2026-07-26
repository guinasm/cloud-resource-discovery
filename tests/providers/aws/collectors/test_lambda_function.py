from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.lambda_function import LambdaFunctionCollector
from crd.providers.aws.provider import AwsCollectionContext


def test_collect_returns_empty_list_when_no_functions(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"Functions": []}]

    assert LambdaFunctionCollector().collect(aws_context) == []


def test_collect_normalizes_function_and_fetches_tags(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [
        {
            "Functions": [
                {
                    "FunctionName": "discovery",
                    "FunctionArn": "arn:aws:lambda:sa-east-1:123456789012:function:discovery",
                    "Runtime": "python3.13",
                    "MemorySize": 512,
                    "Timeout": 300,
                    "Architectures": ["arm64"],
                    "PackageType": "Zip",
                }
            ]
        }
    ]
    client.list_tags.return_value = {"Tags": {"project": "crd"}}

    [resource] = LambdaFunctionCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "lambda"
    assert resource.resource_type == "function"
    assert resource.resource_id == "discovery"
    assert resource.native_id == "arn:aws:lambda:sa-east-1:123456789012:function:discovery"
    assert resource.tags == {"project": "crd"}
    assert resource.metadata["runtime"] == "python3.13"
    assert resource.metadata["memory_size"] == 512


def test_collect_aggregates_across_multiple_pages(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [
        {"Functions": [{"FunctionName": "a", "FunctionArn": "arn:a"}]},
        {"Functions": [{"FunctionName": "b", "FunctionArn": "arn:b"}]},
    ]
    client.list_tags.return_value = {"Tags": {}}

    resources = LambdaFunctionCollector().collect(aws_context)

    assert {r.resource_id for r in resources} == {"a", "b"}


def test_collect_propagates_client_errors(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "Throttling", "Message": "slow down"}}, "ListFunctions"
    )

    with pytest.raises(ClientError):
        LambdaFunctionCollector().collect(aws_context)
