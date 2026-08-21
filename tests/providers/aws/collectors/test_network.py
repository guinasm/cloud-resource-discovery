from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.network import (
    SecurityGroupCollector,
    SubnetCollector,
    VpcCollector,
)
from crd.providers.aws.provider import AwsCollectionContext


class TestVpcCollector:
    def test_collect_returns_empty_list_when_no_vpcs(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [{"Vpcs": []}]

        assert VpcCollector().collect(aws_context) == []

    def test_collect_normalizes_and_aggregates_across_pages(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {
                "Vpcs": [
                    {
                        "VpcId": "vpc-1",
                        "CidrBlock": "10.0.0.0/16",
                        "IsDefault": False,
                        "State": "available",
                        "Tags": [{"Key": "Name", "Value": "core-vpc"}],
                    }
                ]
            },
            {"Vpcs": [{"VpcId": "vpc-2", "CidrBlock": "10.1.0.0/16", "IsDefault": True}]},
        ]

        resources = VpcCollector().collect(aws_context)

        assert {r.resource_id for r in resources} == {"vpc-1", "vpc-2"}
        vpc_1 = next(r for r in resources if r.resource_id == "vpc-1")
        assert vpc_1.resource_type == "vpc"
        assert vpc_1.name == "core-vpc"
        assert vpc_1.native_id == "arn:aws:ec2:sa-east-1:123456789012:vpc/vpc-1"
        assert vpc_1.metadata["cidr_block"] == "10.0.0.0/16"
        assert vpc_1.metadata["is_default"] is False

    def test_collect_propagates_client_errors(self, aws_context: AwsCollectionContext) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.side_effect = ClientError(
            {"Error": {"Code": "Throttling", "Message": "slow down"}}, "DescribeVpcs"
        )

        with pytest.raises(ClientError):
            VpcCollector().collect(aws_context)


class TestSubnetCollector:
    def test_collect_returns_empty_list_when_no_subnets(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [{"Subnets": []}]

        assert SubnetCollector().collect(aws_context) == []

    def test_collect_normalizes_subnet_fields(self, aws_context: AwsCollectionContext) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {
                "Subnets": [
                    {
                        "SubnetId": "subnet-1",
                        "VpcId": "vpc-1",
                        "CidrBlock": "10.0.1.0/24",
                        "AvailabilityZone": "sa-east-1a",
                        "AvailableIpAddressCount": 250,
                        "MapPublicIpOnLaunch": True,
                        "Tags": [{"Key": "Name", "Value": "public-a"}],
                    }
                ]
            }
        ]

        [resource] = SubnetCollector().collect(aws_context)

        assert resource.resource_type == "subnet"
        assert resource.resource_id == "subnet-1"
        assert resource.name == "public-a"
        assert resource.native_id == "arn:aws:ec2:sa-east-1:123456789012:subnet/subnet-1"
        assert resource.metadata["vpc_id"] == "vpc-1"
        assert resource.metadata["map_public_ip_on_launch"] is True

    def test_collect_propagates_client_errors(self, aws_context: AwsCollectionContext) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.side_effect = ClientError(
            {"Error": {"Code": "Throttling", "Message": "slow down"}}, "DescribeSubnets"
        )

        with pytest.raises(ClientError):
            SubnetCollector().collect(aws_context)


class TestSecurityGroupCollector:
    def test_collect_returns_empty_list_when_no_groups(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [{"SecurityGroups": []}]

        assert SecurityGroupCollector().collect(aws_context) == []

    def test_collect_normalizes_security_group_fields(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {
                "SecurityGroups": [
                    {
                        "GroupId": "sg-1",
                        "GroupName": "web-sg",
                        "VpcId": "vpc-1",
                        "Description": "allows web traffic",
                        "IpPermissions": [{"IpProtocol": "tcp"}],
                        "IpPermissionsEgress": [],
                    }
                ]
            }
        ]

        [resource] = SecurityGroupCollector().collect(aws_context)

        assert resource.resource_type == "security_group"
        assert resource.resource_id == "sg-1"
        assert resource.name == "web-sg"
        assert resource.native_id == "arn:aws:ec2:sa-east-1:123456789012:security-group/sg-1"
        assert resource.metadata["inbound_rule_count"] == 1
        assert resource.metadata["outbound_rule_count"] == 0

    def test_collect_propagates_client_errors(self, aws_context: AwsCollectionContext) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.side_effect = ClientError(
            {"Error": {"Code": "Throttling", "Message": "slow down"}}, "DescribeSecurityGroups"
        )

        with pytest.raises(ClientError):
            SecurityGroupCollector().collect(aws_context)
