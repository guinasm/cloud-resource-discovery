"""Service Bus queue and topic collectors - equivalent of `aws.sqs.queue`
and `aws.sns.topic`.

Chosen over Storage Queues / Event Grid as the closer feature match: Service
Bus queues support dead-lettering and sessions like SQS, and Service Bus
topics are subscription-based pub/sub like SNS, sharing one client and
namespace concept.

Unlike SQS/SNS, queues and topics are not top-level, subscription-flat
resources - they live inside a Service Bus *namespace*, which must be
listed first. Individual queues/topics also aren't independently taggable
or regional in ARM; both are inherited from the parent namespace here, the
same reasoning `network.py`'s `SubnetCollector` applies to subnets.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.servicebus import ServiceBusManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import (
    provenance,
    require_subscription_id,
    resource_group_from_id,
)
from crd.providers.azure.provider import AzureCollectionContext


class ServiceBusQueueCollector:
    """Collects Service Bus queues as `Resource`s with `resource_type="queue"`."""

    name = "azure.servicebus.queue"
    service = "servicebus"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every queue in every Service Bus namespace in the subscription."""
        client = ServiceBusManagementClient(context.credential, require_subscription_id(context))
        resources: list[Resource] = []
        for namespace in client.namespaces.list():
            resource_group = resource_group_from_id(namespace.id)
            if resource_group is None or namespace.name is None:
                continue
            for queue in client.queues.list_by_namespace(resource_group, namespace.name):
                resources.append(self._normalize(queue, namespace, context))
        return resources

    def _normalize(self, queue: Any, namespace: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `SBQueue` entry (with its parent namespace) into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="queue",
            resource_id=f"{namespace.name}/{queue.name}",
            name=queue.name,
            native_id=queue.id,
            region=namespace.location,
            account=context.account,
            tags={},  # Queues inherit the namespace; not independently taggable.
            metadata={
                "namespace": namespace.name,
                "status": queue.status,
                "max_size_in_megabytes": queue.max_size_in_megabytes,
                "requires_duplicate_detection": queue.requires_duplicate_detection,
                "dead_lettering_on_message_expiration": queue.dead_lettering_on_message_expiration,
            },
            provenance=provenance(self.name),
        )


class ServiceBusTopicCollector:
    """Collects Service Bus topics as `Resource`s with `resource_type="topic"`."""

    name = "azure.servicebus.topic"
    service = "servicebus"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every topic in every Service Bus namespace in the subscription."""
        client = ServiceBusManagementClient(context.credential, require_subscription_id(context))
        resources: list[Resource] = []
        for namespace in client.namespaces.list():
            resource_group = resource_group_from_id(namespace.id)
            if resource_group is None or namespace.name is None:
                continue
            for topic in client.topics.list_by_namespace(resource_group, namespace.name):
                resources.append(self._normalize(topic, namespace, context))
        return resources

    def _normalize(self, topic: Any, namespace: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `SBTopic` entry (with its parent namespace) into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="topic",
            resource_id=f"{namespace.name}/{topic.name}",
            name=topic.name,
            native_id=topic.id,
            region=namespace.location,
            account=context.account,
            tags={},
            metadata={
                "namespace": namespace.name,
                "status": topic.status,
                "max_size_in_megabytes": topic.max_size_in_megabytes,
                "support_ordering": topic.support_ordering,
            },
            provenance=provenance(self.name),
        )
