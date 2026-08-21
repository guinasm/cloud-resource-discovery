from __future__ import annotations

from pytest_mock import MockerFixture

from crd.core.registry import CollectorRegistry
from crd.providers.azure.bootstrap import build_azure_collectors, register_azure_collectors
from crd.providers.azure.provider import AzureCollectionContext, AzureDiscoveryProvider


def test_build_azure_collectors_returns_the_registered_collectors() -> None:
    names = {collector.name for collector in build_azure_collectors()}

    assert names == {
        "azure.compute.virtual_machine",
        "azure.network.virtual_network",
        "azure.network.subnet",
        "azure.network.security_group",
        "azure.storage.storage_account",
        "azure.authorization.role_definition",
        "azure.authorization.role_assignment",
        "azure.web.function_app",
        "azure.sql.database",
        "azure.network.load_balancer",
        "azure.cosmosdb.database_account",
        "azure.servicebus.queue",
        "azure.servicebus.topic",
    }


def test_register_azure_collectors_populates_the_registry() -> None:
    registry = register_azure_collectors(CollectorRegistry())

    assert len(registry) == 13


def test_provider_build_context_uses_the_built_credential(mocker: MockerFixture) -> None:
    fake_credential = mocker.Mock(name="TokenCredential")
    mocker.patch(
        "crd.providers.azure.provider.build_credential", return_value=fake_credential
    )
    provider = AzureDiscoveryProvider(collectors=[])

    context = provider.build_context(
        run_id="run-1", region=None, account="00000000-0000-0000-0000-000000000000"
    )

    assert isinstance(context, AzureCollectionContext)
    assert context.run_id == "run-1"
    assert context.account == "00000000-0000-0000-0000-000000000000"
    assert context.credential is fake_credential


def test_provider_name_is_stable() -> None:
    assert AzureDiscoveryProvider(collectors=[]).name == "azure"


def test_build_collectors_returns_what_was_injected() -> None:
    class FakeCollector:
        name = "azure.fake"
        service = "fake"

        def collect(self, context: object) -> list[object]:
            return []

    collector = FakeCollector()
    provider = AzureDiscoveryProvider(collectors=[collector])

    assert provider.build_collectors() == [collector]
