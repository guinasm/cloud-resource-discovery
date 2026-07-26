from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.rds import RdsInstanceCollector
from crd.providers.aws.provider import AwsCollectionContext


def _db_instance(instance_id: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "DBInstanceIdentifier": instance_id,
        "DBInstanceArn": f"arn:aws:rds:sa-east-1:123456789012:db:{instance_id}",
        "DBInstanceClass": "db.t3.micro",
        "Engine": "postgres",
        "EngineVersion": "15.4",
        "DBInstanceStatus": "available",
        "MultiAZ": False,
        "StorageType": "gp3",
        "AllocatedStorage": 20,
        "PubliclyAccessible": False,
        "DBSubnetGroup": {"VpcId": "vpc-1"},
        "TagList": [{"Key": "env", "Value": "prod"}],
    }
    base.update(overrides)
    return base


def test_collect_returns_empty_list_when_no_instances(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"DBInstances": []}]

    assert RdsInstanceCollector().collect(aws_context) == []


def test_collect_normalizes_instance_fields(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [
        {"DBInstances": [_db_instance("db-1")]}
    ]

    [resource] = RdsInstanceCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "rds"
    assert resource.resource_type == "instance"
    assert resource.resource_id == "db-1"
    assert resource.native_id == "arn:aws:rds:sa-east-1:123456789012:db:db-1"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["instance_class"] == "db.t3.micro"
    assert resource.metadata["engine"] == "postgres"
    assert resource.metadata["multi_az"] is False
    assert resource.metadata["vpc_id"] == "vpc-1"


def test_collect_aggregates_across_multiple_pages(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [
        {"DBInstances": [_db_instance("db-1")]},
        {"DBInstances": [_db_instance("db-2")]},
    ]

    resources = RdsInstanceCollector().collect(aws_context)

    assert {r.resource_id for r in resources} == {"db-1", "db-2"}


def test_collect_propagates_client_errors(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "Throttling", "Message": "slow down"}}, "DescribeDBInstances"
    )

    with pytest.raises(ClientError):
        RdsInstanceCollector().collect(aws_context)
