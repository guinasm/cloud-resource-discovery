from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.service_bus import (
    ServiceBusQueueCollector,
    ServiceBusTopicCollector,
)
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch(
        "crd.providers.azure.collectors.service_bus.ServiceBusManagementClient"
    )
    return client_cls.return_value


def _namespace(name: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"/subscriptions/sub/resourceGroups/rg/providers/Microsoft.ServiceBus/namespaces/{name}",
        name=name,
        location="eastus",
        tags={},
        sku=SimpleNamespace(name="Standard"),
    )


class TestServiceBusQueueCollector:
    def test_collect_returns_empty_list_when_no_namespaces(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.namespaces.list.return_value = []

        assert ServiceBusQueueCollector().collect(azure_context) == []

    def test_collect_normalizes_queue_fields(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.namespaces.list.return_value = [_namespace("crd-ns")]
        queue = SimpleNamespace(
            id="/subscriptions/sub/.../queues/orders",
            name="orders",
            status="Active",
            max_size_in_megabytes=1024,
            requires_duplicate_detection=False,
            dead_lettering_on_message_expiration=True,
        )
        mock_client.queues.list_by_namespace.return_value = [queue]

        [resource] = ServiceBusQueueCollector().collect(azure_context)

        assert resource.provider == "azure"
        assert resource.service == "servicebus"
        assert resource.resource_type == "queue"
        assert resource.resource_id == "crd-ns/orders"
        assert resource.region == "eastus"
        assert resource.tags == {}
        assert resource.metadata["namespace"] == "crd-ns"
        assert resource.metadata["dead_lettering_on_message_expiration"] is True

    def test_collect_propagates_client_errors(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.namespaces.list.side_effect = RuntimeError("throttled")

        with pytest.raises(RuntimeError):
            ServiceBusQueueCollector().collect(azure_context)


class TestServiceBusTopicCollector:
    def test_collect_returns_empty_list_when_no_namespaces(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.namespaces.list.return_value = []

        assert ServiceBusTopicCollector().collect(azure_context) == []

    def test_collect_normalizes_topic_fields(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.namespaces.list.return_value = [_namespace("crd-ns")]
        topic = SimpleNamespace(
            id="/subscriptions/sub/.../topics/alerts",
            name="alerts",
            status="Active",
            max_size_in_megabytes=1024,
            support_ordering=True,
        )
        mock_client.topics.list_by_namespace.return_value = [topic]

        [resource] = ServiceBusTopicCollector().collect(azure_context)

        assert resource.resource_type == "topic"
        assert resource.resource_id == "crd-ns/alerts"
        assert resource.metadata["support_ordering"] is True
