from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.storage import StorageAccountCollector
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.collectors.storage.StorageManagementClient")
    return client_cls.return_value


def test_collect_returns_empty_list_when_no_accounts(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.storage_accounts.list.return_value = []

    assert StorageAccountCollector().collect(azure_context) == []


def test_collect_normalizes_storage_account_fields(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    account_id = (
        "/subscriptions/sub/resourceGroups/rg/providers/"
        "Microsoft.Storage/storageAccounts/mystorage"
    )
    account = SimpleNamespace(
        id=account_id,
        name="mystorage",
        location="eastus",
        tags={"env": "prod"},
        sku=SimpleNamespace(name="Standard_LRS"),
        kind="StorageV2",
        access_tier="Hot",
        allow_blob_public_access=False,
        provisioning_state="Succeeded",
        primary_endpoints=SimpleNamespace(blob="https://mystorage.blob.core.windows.net/"),
    )
    mock_client.storage_accounts.list.return_value = [account]

    [resource] = StorageAccountCollector().collect(azure_context)

    assert resource.provider == "azure"
    assert resource.service == "storage"
    assert resource.resource_type == "storage_account"
    assert resource.resource_id == "mystorage"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["sku"] == "Standard_LRS"
    assert resource.metadata["allow_blob_public_access"] is False
    assert resource.metadata["primary_blob_endpoint"] == "https://mystorage.blob.core.windows.net/"


def test_collect_propagates_client_errors(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.storage_accounts.list.side_effect = RuntimeError("throttled")

    with pytest.raises(RuntimeError):
        StorageAccountCollector().collect(azure_context)
