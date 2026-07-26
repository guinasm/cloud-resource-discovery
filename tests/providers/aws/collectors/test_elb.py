from __future__ import annotations

from crd.providers.aws.collectors.elb import LoadBalancerCollector
from crd.providers.aws.provider import AwsCollectionContext


def _load_balancer(name: str, **overrides: object) -> dict[str, object]:
    arn = f"arn:aws:elasticloadbalancing:sa-east-1:123456789012:loadbalancer/{name}"
    base: dict[str, object] = {
        "LoadBalancerArn": arn,
        "LoadBalancerName": name,
        "Type": "application",
        "Scheme": "internet-facing",
        "State": {"Code": "active"},
        "VpcId": "vpc-1",
        "DNSName": f"{name}.sa-east-1.elb.amazonaws.com",
        "AvailabilityZones": [{"ZoneName": "sa-east-1a"}, {"ZoneName": "sa-east-1b"}],
    }
    base.update(overrides)
    return base


def test_collect_returns_empty_list_when_no_load_balancers(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.get_paginator.return_value.paginate.return_value = [{"LoadBalancers": []}]

    assert LoadBalancerCollector().collect(aws_context) == []


def test_collect_normalizes_load_balancer_and_fetches_tags(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    lb = _load_balancer("web-alb")
    client.get_paginator.return_value.paginate.return_value = [{"LoadBalancers": [lb]}]
    client.describe_tags.return_value = {
        "TagDescriptions": [
            {"ResourceArn": lb["LoadBalancerArn"], "Tags": [{"Key": "env", "Value": "prod"}]}
        ]
    }

    [resource] = LoadBalancerCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "elb"
    assert resource.resource_type == "load_balancer"
    assert resource.resource_id == "web-alb"
    assert resource.native_id == lb["LoadBalancerArn"]
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["type"] == "application"
    assert resource.metadata["availability_zones"] == ["sa-east-1a", "sa-east-1b"]


def test_collect_batches_describe_tags_calls_at_twenty_arns(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    load_balancers = [_load_balancer(f"lb-{i}") for i in range(25)]
    client.get_paginator.return_value.paginate.return_value = [
        {"LoadBalancers": load_balancers}
    ]
    client.describe_tags.return_value = {"TagDescriptions": []}

    resources = LoadBalancerCollector().collect(aws_context)

    assert len(resources) == 25
    assert client.describe_tags.call_count == 2
    first_batch = client.describe_tags.call_args_list[0].kwargs["ResourceArns"]
    second_batch = client.describe_tags.call_args_list[1].kwargs["ResourceArns"]
    assert len(first_batch) == 20
    assert len(second_batch) == 5


def test_collect_defaults_to_empty_tags_when_no_tag_description_returned(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    lb = _load_balancer("untagged-alb")
    client.get_paginator.return_value.paginate.return_value = [{"LoadBalancers": [lb]}]
    client.describe_tags.return_value = {"TagDescriptions": []}

    [resource] = LoadBalancerCollector().collect(aws_context)

    assert resource.tags == {}
