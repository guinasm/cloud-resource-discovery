from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.sql_database import SqlDatabaseCollector
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.collectors.sql_database.SqlManagementClient")
    return client_cls.return_value


def _server(name: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"/subscriptions/sub/resourceGroups/rg/providers/Microsoft.Sql/servers/{name}",
        name=name,
        location="eastus",
        fully_qualified_domain_name=f"{name}.database.windows.net",
    )


def _database(name: str, **overrides: object) -> SimpleNamespace:
    base = dict(
        id=f"/subscriptions/sub/.../databases/{name}",
        name=name,
        location="eastus",
        tags={"env": "prod"},
        sku=SimpleNamespace(name="GP_Gen5_2"),
        status="Online",
        max_size_bytes=1073741824,
        collation="SQL_Latin1_General_CP1_CI_AS",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_collect_returns_empty_list_when_no_servers(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.servers.list.return_value = []

    assert SqlDatabaseCollector().collect(azure_context) == []


def test_collect_excludes_the_master_system_database(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.servers.list.return_value = [_server("sql-srv")]
    mock_client.databases.list_by_server.return_value = [
        _database("master"),
        _database("appdb"),
    ]

    resources = SqlDatabaseCollector().collect(azure_context)

    assert [r.name for r in resources] == ["appdb"]


def test_collect_normalizes_database_fields(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.servers.list.return_value = [_server("sql-srv")]
    mock_client.databases.list_by_server.return_value = [_database("appdb")]

    [resource] = SqlDatabaseCollector().collect(azure_context)

    assert resource.provider == "azure"
    assert resource.service == "sql"
    assert resource.resource_type == "database"
    assert resource.resource_id == "sql-srv/appdb"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["server_name"] == "sql-srv"
    assert resource.metadata["sku"] == "GP_Gen5_2"


def test_collect_aggregates_databases_across_multiple_servers(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.servers.list.return_value = [_server("srv-a"), _server("srv-b")]
    mock_client.databases.list_by_server.return_value = [_database("appdb")]

    resources = SqlDatabaseCollector().collect(azure_context)

    assert {r.resource_id for r in resources} == {"srv-a/appdb", "srv-b/appdb"}
