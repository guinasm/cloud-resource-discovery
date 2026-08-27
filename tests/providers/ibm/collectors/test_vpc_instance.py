from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.ibm.collectors.vpc_instance import VpcInstanceCollector
from crd.providers.ibm.provider import IbmCollectionContext


@pytest.fixture
def mock_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.vpc_instance.build_vpc_client")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.vpc_instance.InstancesPager")
    return pager_cls.return_value


def test_collect_returns_empty_list_when_no_instances(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = []

    assert VpcInstanceCollector().collect(ibm_context) == []


def test_collect_normalizes_instance_fields(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = [
        {
            "id": "0717_1234",
            "name": "my-instance",
            "crn": "crn:v1:bluemix:public:is:us-south:a/account::instance:0717_1234",
            "status": "running",
            "profile": {"name": "bx2-4x16"},
            "vpc": {"id": "vpc-1", "name": "my-vpc"},
            "zone": {"name": "us-south-1"},
            "memory": 16,
            "vcpu": {"count": 4},
            "bandwidth": 4000,
            "resource_group": {"id": "rg-1"},
        }
    ]

    [resource] = VpcInstanceCollector().collect(ibm_context)

    assert resource.provider == "ibm"
    assert resource.service == "vpc"
    assert resource.resource_type == "instance"
    assert resource.resource_id == "0717_1234"
    assert resource.region == "us-south"
    assert resource.tags == {}
    assert resource.metadata["status"] == "running"
    assert resource.metadata["profile"] == "bx2-4x16"
    assert resource.metadata["vpc_id"] == "vpc-1"
    assert resource.metadata["zone"] == "us-south-1"
    assert resource.metadata["vcpu_count"] == 4


def test_collect_propagates_client_errors(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.side_effect = RuntimeError("throttled")

    with pytest.raises(RuntimeError):
        VpcInstanceCollector().collect(ibm_context)
