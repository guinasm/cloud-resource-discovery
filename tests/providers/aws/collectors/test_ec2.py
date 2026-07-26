from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.ec2 import Ec2InstanceCollector
from crd.providers.aws.provider import AwsCollectionContext


def _reservation(*instances: dict[str, object]) -> dict[str, object]:
    return {"Reservations": [{"Instances": list(instances)}]}


def _instance(instance_id: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "InstanceId": instance_id,
        "InstanceType": "t3.micro",
        "State": {"Name": "running"},
        "VpcId": "vpc-1",
        "SubnetId": "subnet-1",
        "PrivateIpAddress": "10.0.0.1",
        "SecurityGroups": [{"GroupId": "sg-1"}],
        "Placement": {"AvailabilityZone": "sa-east-1a"},
        "Tags": [{"Key": "Name", "Value": "api-prod"}],
    }
    base.update(overrides)
    return base


def test_collect_returns_empty_list_when_no_reservations(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"Reservations": []}]

    resources = Ec2InstanceCollector().collect(aws_context)

    assert resources == []


def test_collect_normalizes_instance_fields(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [_reservation(_instance("i-1"))]

    [resource] = Ec2InstanceCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "ec2"
    assert resource.resource_type == "instance"
    assert resource.resource_id == "i-1"
    assert resource.name == "api-prod"
    assert resource.native_id == "arn:aws:ec2:sa-east-1:123456789012:instance/i-1"
    assert resource.tags == {"Name": "api-prod"}
    assert resource.metadata["instance_type"] == "t3.micro"
    assert resource.metadata["state"] == "running"
    assert resource.metadata["security_group_ids"] == ["sg-1"]
    assert resource.provenance is not None
    assert resource.provenance.collector == "aws.ec2.instance"


def test_collect_aggregates_instances_across_multiple_pages(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [
        _reservation(_instance("i-1")),
        _reservation(_instance("i-2")),
    ]

    resources = Ec2InstanceCollector().collect(aws_context)

    assert {r.resource_id for r in resources} == {"i-1", "i-2"}


def test_collect_propagates_client_errors_for_engine_level_isolation(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.side_effect = ClientError(
        {"Error": {"Code": "UnauthorizedOperation", "Message": "denied"}}, "DescribeInstances"
    )

    with pytest.raises(ClientError):
        Ec2InstanceCollector().collect(aws_context)
