from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.ibm.collectors.load_balancer import LoadBalancerCollector
from crd.providers.ibm.provider import IbmCollectionContext


@pytest.fixture
def mock_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.load_balancer.build_vpc_client")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.load_balancer.LoadBalancersPager")
    return pager_cls.return_value


def test_collect_returns_empty_list_when_no_load_balancers(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = []

    assert LoadBalancerCollector().collect(ibm_context) == []


def test_collect_normalizes_load_balancer_fields(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = [
        {
            "id": "lb-1",
            "name": "my-lb",
            "crn": "crn:v1:bluemix:public:is:us-south:a/account::load-balancer:lb-1",
            "is_public": True,
            "operating_status": "online",
            "provisioning_status": "active",
            "hostname": "my-lb.us-south.lb.appdomain.cloud",
            "profile": {"name": "network-fixed"},
            "listeners": [{"id": "l-1"}],
            "pools": [{"id": "p-1"}, {"id": "p-2"}],
            "subnets": [{"id": "subnet-1"}],
            "resource_group": {"id": "rg-1"},
        }
    ]

    [resource] = LoadBalancerCollector().collect(ibm_context)

    assert resource.resource_type == "load_balancer"
    assert resource.metadata["is_public"] is True
    assert resource.metadata["operating_status"] == "online"
    assert resource.metadata["listener_count"] == 1
    assert resource.metadata["pool_count"] == 2


def test_collect_propagates_client_errors(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.side_effect = RuntimeError("throttled")

    with pytest.raises(RuntimeError):
        LoadBalancerCollector().collect(ibm_context)
