from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.function_app import FunctionAppCollector
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.collectors.function_app.WebSiteManagementClient")
    return client_cls.return_value


def _site(name: str, kind: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"/subscriptions/sub/resourceGroups/rg/providers/Microsoft.Web/sites/{name}",
        name=name,
        location="eastus",
        tags={},
        kind=kind,
        state="Running",
        https_only=True,
        default_host_name=f"{name}.azurewebsites.net",
    )


def test_collect_returns_empty_list_when_no_sites(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.web_apps.list.return_value = []

    assert FunctionAppCollector().collect(azure_context) == []


def test_collect_only_includes_function_apps(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.web_apps.list.return_value = [
        _site("my-func", "functionapp,linux"),
        _site("my-webapp", "app,linux"),
    ]

    resources = FunctionAppCollector().collect(azure_context)

    assert [r.resource_id for r in resources] == ["my-func"]


def test_collect_normalizes_function_app_fields(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.web_apps.list.return_value = [_site("my-func", "functionapp,linux")]

    [resource] = FunctionAppCollector().collect(azure_context)

    assert resource.provider == "azure"
    assert resource.service == "web"
    assert resource.resource_type == "function_app"
    assert resource.metadata["state"] == "Running"
    assert resource.metadata["https_only"] is True
