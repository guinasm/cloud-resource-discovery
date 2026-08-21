from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from crd.core.models.resource import Resource
from crd.providers.azure.enrichers.cost import AzureCostEnricher
from crd.providers.azure.provider import AzureCollectionContext
from tests.conftest import make_resource


def _vm_resource(**metadata_overrides: object) -> Resource:
    metadata: dict[str, object] = {"vm_size": "Standard_D2s_v3", "pricing_model": "pay-as-you-go"}
    metadata.update(metadata_overrides)
    return make_resource(
        provider="azure",
        resource_id="vm-1",
        service="compute",
        resource_type="virtual_machine",
        native_id=(
            "/subscriptions/sub/resourceGroups/rg/providers/"
            "Microsoft.Compute/virtualMachines/vm-1"
        ),
        region="eastus",
        metadata=metadata,
    )


def _sql_resource(**metadata_overrides: object) -> Resource:
    metadata: dict[str, object] = {"sku": "GP_Gen5_2"}
    metadata.update(metadata_overrides)
    return make_resource(
        provider="azure",
        resource_id="srv/appdb",
        service="sql",
        resource_type="database",
        native_id="/subscriptions/sub/.../databases/appdb",
        region="eastus",
        metadata=metadata,
    )


def _usage_based_resource(service: str, resource_type: str) -> Resource:
    return make_resource(
        provider="azure",
        resource_id="res-1",
        service=service,
        resource_type=resource_type,
        native_id=f"/subscriptions/sub/.../{resource_type}/res-1",
        region="eastus",
    )


def _cost_query_result(amount: float, currency: str = "USD") -> SimpleNamespace:
    return SimpleNamespace(
        columns=[SimpleNamespace(name="Cost"), SimpleNamespace(name="Currency")],
        rows=[[amount, currency]],
    )


def _empty_cost_query_result() -> SimpleNamespace:
    return SimpleNamespace(
        columns=[SimpleNamespace(name="Cost"), SimpleNamespace(name="Currency")], rows=[]
    )


@pytest.fixture
def cost_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.enrichers.cost.CostManagementClient")
    return client_cls.return_value


def _mock_retail_prices(mocker: MockerFixture, items: list[dict[str, object]]) -> MagicMock:
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps({"Items": items}).encode()
    return mocker.patch(
        "crd.providers.azure.enrichers.cost.urllib.request.urlopen", return_value=response
    )


def test_non_cost_enriched_resources_are_left_untouched(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace
) -> None:
    vnet = make_resource(
        provider="azure", resource_id="vnet-1", service="network", resource_type="virtual_network"
    )

    [result] = AzureCostEnricher().enrich([vnet], azure_context)

    assert result.cost is None
    cost_client.query.usage.assert_not_called()


def test_vm_uses_cost_management_when_it_has_data(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace
) -> None:
    cost_client.query.usage.return_value = _cost_query_result(1.234)

    [result] = AzureCostEnricher().enrich([_vm_resource()], azure_context)

    assert result.cost is not None
    assert result.cost.amount == 1.234
    assert result.cost.source == "azure-cost-management"
    assert result.cost.confidence == "high"
    assert result.cost.metadata["pricing_model"] == "pay-as-you-go"


def test_vm_falls_back_to_retail_price_when_cost_management_has_no_data(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace, mocker: MockerFixture
) -> None:
    cost_client.query.usage.return_value = _empty_cost_query_result()
    _mock_retail_prices(mocker, [{"retailPrice": 0.096, "productName": "Virtual Machines D2s v3"}])

    [result] = AzureCostEnricher().enrich([_vm_resource()], azure_context)

    assert result.cost is not None
    assert result.cost.amount == 0.096
    assert result.cost.source == "azure-retail-prices-api"
    assert result.cost.confidence == "medium"


def test_vm_retail_price_skips_windows_entries(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace, mocker: MockerFixture
) -> None:
    cost_client.query.usage.return_value = _empty_cost_query_result()
    _mock_retail_prices(
        mocker,
        [
            {"retailPrice": 0.192, "productName": "Virtual Machines D2s v3 Windows"},
            {"retailPrice": 0.096, "productName": "Virtual Machines D2s v3"},
        ],
    )

    [result] = AzureCostEnricher().enrich([_vm_resource()], azure_context)

    assert result.cost.amount == 0.096


def test_spot_vm_never_gets_a_retail_price_estimate(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace, mocker: MockerFixture
) -> None:
    cost_client.query.usage.return_value = _empty_cost_query_result()
    urlopen = _mock_retail_prices(mocker, [{"retailPrice": 0.096, "productName": "VM"}])

    [result] = AzureCostEnricher().enrich(
        [_vm_resource(pricing_model="spot")], azure_context
    )

    assert result.cost is None
    urlopen.assert_not_called()


def test_sql_database_falls_back_to_retail_price(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace, mocker: MockerFixture
) -> None:
    cost_client.query.usage.return_value = _empty_cost_query_result()
    _mock_retail_prices(mocker, [{"retailPrice": 0.5}])

    [result] = AzureCostEnricher().enrich([_sql_resource()], azure_context)

    assert result.cost is not None
    assert result.cost.amount == 0.5
    assert result.cost.source == "azure-retail-prices-api"


@pytest.mark.parametrize(
    ("service", "resource_type"),
    [
        ("web", "function_app"),
        ("cosmosdb", "database_account"),
        ("servicebus", "queue"),
        ("servicebus", "topic"),
        ("network", "load_balancer"),
        ("storage", "storage_account"),
    ],
)
def test_usage_based_resources_use_cost_management_only(
    azure_context: AzureCollectionContext,
    cost_client: SimpleNamespace,
    mocker: MockerFixture,
    service: str,
    resource_type: str,
) -> None:
    cost_client.query.usage.return_value = _cost_query_result(0.42)
    urlopen = _mock_retail_prices(mocker, [{"retailPrice": 1.0}])

    [result] = AzureCostEnricher().enrich(
        [_usage_based_resource(service, resource_type)], azure_context
    )

    assert result.cost is not None
    assert result.cost.amount == 0.42
    assert result.cost.metadata["pricing_model"] == "usage-based"
    urlopen.assert_not_called()


def test_usage_based_resources_stay_uncosted_without_cost_management_data(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace
) -> None:
    cost_client.query.usage.return_value = _empty_cost_query_result()

    [result] = AzureCostEnricher().enrich(
        [_usage_based_resource("web", "function_app")], azure_context
    )

    assert result.cost is None


def test_cost_management_errors_fall_back_instead_of_raising(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace, mocker: MockerFixture
) -> None:
    cost_client.query.usage.side_effect = RuntimeError("throttled")
    _mock_retail_prices(mocker, [{"retailPrice": 0.096, "productName": "VM"}])

    [result] = AzureCostEnricher().enrich([_vm_resource()], azure_context)

    assert result.cost is not None
    assert result.cost.source == "azure-retail-prices-api"


def test_all_lookups_failing_does_not_raise(
    azure_context: AzureCollectionContext, cost_client: SimpleNamespace, mocker: MockerFixture
) -> None:
    cost_client.query.usage.side_effect = RuntimeError("throttled")
    mocker.patch(
        "crd.providers.azure.enrichers.cost.urllib.request.urlopen",
        side_effect=RuntimeError("network error"),
    )

    [result] = AzureCostEnricher().enrich([_vm_resource()], azure_context)

    assert result.cost is None
