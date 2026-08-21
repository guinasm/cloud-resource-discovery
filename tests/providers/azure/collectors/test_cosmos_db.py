from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.cosmos_db import CosmosDbAccountCollector
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.collectors.cosmos_db.CosmosDBManagementClient")
    return client_cls.return_value


def test_collect_returns_empty_list_when_no_accounts(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.database_accounts.list.return_value = []

    assert CosmosDbAccountCollector().collect(azure_context) == []


def test_collect_normalizes_account_fields(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    account_id = (
        "/subscriptions/sub/resourceGroups/rg/providers/"
        "Microsoft.DocumentDB/databaseAccounts/mycosmos"
    )
    read_locations = [
        SimpleNamespace(location_name="East US"),
        SimpleNamespace(location_name="West US"),
    ]
    account = SimpleNamespace(
        id=account_id,
        name="mycosmos",
        location="eastus",
        tags={"env": "prod"},
        kind="GlobalDocumentDB",
        provisioning_state="Succeeded",
        enable_free_tier=False,
        document_endpoint="https://mycosmos.documents.azure.com:443/",
        read_locations=read_locations,
    )
    mock_client.database_accounts.list.return_value = [account]

    [resource] = CosmosDbAccountCollector().collect(azure_context)

    assert resource.provider == "azure"
    assert resource.service == "cosmosdb"
    assert resource.resource_type == "database_account"
    assert resource.metadata["kind"] == "GlobalDocumentDB"
    assert resource.metadata["read_regions"] == ["East US", "West US"]


def test_collect_propagates_client_errors(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.database_accounts.list.side_effect = RuntimeError("throttled")

    with pytest.raises(RuntimeError):
        CosmosDbAccountCollector().collect(azure_context)
