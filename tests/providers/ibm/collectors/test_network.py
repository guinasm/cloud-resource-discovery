from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.ibm.collectors.network import (
    SecurityGroupCollector,
    SubnetCollector,
    VpcCollector,
)
from crd.providers.ibm.provider import IbmCollectionContext


@pytest.fixture
def mock_vpc_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.network.build_vpc_client")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.network.VpcsPager")
    return pager_cls.return_value


@pytest.fixture
def mock_subnet_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.network.build_vpc_client")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.network.SubnetsPager")
    return pager_cls.return_value


@pytest.fixture
def mock_security_group_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.network.build_vpc_client")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.network.SecurityGroupsPager")
    return pager_cls.return_value


class TestVpcCollector:
    def test_collect_returns_empty_list_when_no_vpcs(
        self, ibm_context: IbmCollectionContext, mock_vpc_pager: SimpleNamespace
    ) -> None:
        mock_vpc_pager.get_all.return_value = []

        assert VpcCollector().collect(ibm_context) == []

    def test_collect_normalizes_vpc_fields(
        self, ibm_context: IbmCollectionContext, mock_vpc_pager: SimpleNamespace
    ) -> None:
        mock_vpc_pager.get_all.return_value = [
            {
                "id": "vpc-1",
                "name": "my-vpc",
                "crn": "crn:v1:bluemix:public:is:us-south:a/account::vpc:vpc-1",
                "status": "available",
                "classic_access": False,
                "resource_group": {"id": "rg-1"},
            }
        ]

        [resource] = VpcCollector().collect(ibm_context)

        assert resource.resource_type == "vpc"
        assert resource.resource_id == "vpc-1"
        assert resource.region == "us-south"
        assert resource.metadata["status"] == "available"
        assert resource.metadata["classic_access"] is False

    def test_collect_propagates_client_errors(
        self, ibm_context: IbmCollectionContext, mock_vpc_pager: SimpleNamespace
    ) -> None:
        mock_vpc_pager.get_all.side_effect = RuntimeError("denied")

        with pytest.raises(RuntimeError):
            VpcCollector().collect(ibm_context)


class TestSubnetCollector:
    def test_collect_returns_empty_list_when_no_subnets(
        self, ibm_context: IbmCollectionContext, mock_subnet_pager: SimpleNamespace
    ) -> None:
        mock_subnet_pager.get_all.return_value = []

        assert SubnetCollector().collect(ibm_context) == []

    def test_collect_normalizes_subnet_fields(
        self, ibm_context: IbmCollectionContext, mock_subnet_pager: SimpleNamespace
    ) -> None:
        mock_subnet_pager.get_all.return_value = [
            {
                "id": "subnet-1",
                "name": "my-subnet",
                "crn": "crn:v1:bluemix:public:is:us-south:a/account::subnet:subnet-1",
                "status": "available",
                "vpc": {"id": "vpc-1", "name": "my-vpc"},
                "zone": {"name": "us-south-1"},
                "ipv4_cidr_block": "10.0.0.0/24",
                "available_ipv4_address_count": 250,
                "total_ipv4_address_count": 256,
                "resource_group": {"id": "rg-1"},
            }
        ]

        [resource] = SubnetCollector().collect(ibm_context)

        assert resource.resource_type == "subnet"
        assert resource.metadata["vpc_id"] == "vpc-1"
        assert resource.metadata["zone"] == "us-south-1"
        assert resource.metadata["ipv4_cidr_block"] == "10.0.0.0/24"


class TestSecurityGroupCollector:
    def test_collect_returns_empty_list_when_no_groups(
        self, ibm_context: IbmCollectionContext, mock_security_group_pager: SimpleNamespace
    ) -> None:
        mock_security_group_pager.get_all.return_value = []

        assert SecurityGroupCollector().collect(ibm_context) == []

    def test_collect_normalizes_security_group_fields(
        self, ibm_context: IbmCollectionContext, mock_security_group_pager: SimpleNamespace
    ) -> None:
        mock_security_group_pager.get_all.return_value = [
            {
                "id": "sg-1",
                "name": "my-sg",
                "crn": "crn:v1:bluemix:public:is:us-south:a/account::security-group:sg-1",
                "vpc": {"id": "vpc-1", "name": "my-vpc"},
                "rules": [{"id": "rule-1"}, {"id": "rule-2"}],
                "targets": [{"id": "target-1"}],
                "resource_group": {"id": "rg-1"},
            }
        ]

        [resource] = SecurityGroupCollector().collect(ibm_context)

        assert resource.resource_type == "security_group"
        assert resource.metadata["rule_count"] == 2
        assert resource.metadata["target_count"] == 1

    def test_collect_propagates_client_errors(
        self, ibm_context: IbmCollectionContext, mock_security_group_pager: SimpleNamespace
    ) -> None:
        mock_security_group_pager.get_all.side_effect = RuntimeError("throttled")

        with pytest.raises(RuntimeError):
            SecurityGroupCollector().collect(ibm_context)
