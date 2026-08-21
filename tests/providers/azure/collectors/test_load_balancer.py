from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.load_balancer import LoadBalancerCollector
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch(
        "crd.providers.azure.collectors.load_balancer.NetworkManagementClient"
    )
    return client_cls.return_value


def test_collect_returns_empty_list_when_no_load_balancers(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.load_balancers.list_all.return_value = []

    assert LoadBalancerCollector().collect(azure_context) == []


def test_collect_normalizes_load_balancer_fields(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    lb = SimpleNamespace(
        id="/subscriptions/sub/resourceGroups/rg/providers/Microsoft.Network/loadBalancers/web-lb",
        name="web-lb",
        location="eastus",
        tags={"env": "prod"},
        sku=SimpleNamespace(name="Standard"),
        frontend_ip_configurations=[SimpleNamespace()],
        backend_address_pools=[SimpleNamespace(), SimpleNamespace()],
        provisioning_state="Succeeded",
    )
    mock_client.load_balancers.list_all.return_value = [lb]

    [resource] = LoadBalancerCollector().collect(azure_context)

    assert resource.provider == "azure"
    assert resource.service == "network"
    assert resource.resource_type == "load_balancer"
    assert resource.metadata["sku"] == "Standard"
    assert resource.metadata["frontend_ip_count"] == 1
    assert resource.metadata["backend_pool_count"] == 2


def test_collect_propagates_client_errors(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.load_balancers.list_all.side_effect = RuntimeError("throttled")

    with pytest.raises(RuntimeError):
        LoadBalancerCollector().collect(azure_context)
