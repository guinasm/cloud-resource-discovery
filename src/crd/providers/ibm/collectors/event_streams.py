"""IBM Event Streams collector - equivalent of AWS's SQS+SNS pair /
Azure's Service Bus queue+topic pair, **coarser** than either.

Event Streams is Kafka-as-a-service: unlike SQS/SNS (two separate resource
kinds) and Service Bus (queues and topics enumerated separately), IBM's
Resource Controller only exposes the Event Streams **instance** - individual
Kafka topics are a data-plane concept reachable through the Kafka Admin API
itself, not a Resource-Controller-listable resource. This collector is
therefore instance-level only, documented here as a coarser granularity than
the AWS/Azure equivalents, not a missing "topics" collector that was
overlooked - see docs/ADR-008-ibm-cloud-provider.md and TODO.md.
"""

from __future__ import annotations

from typing import Any

from crd.core.models.resource import Resource
from crd.providers.ibm.collectors._util import (
    list_resource_instances_by_prefix,
    provenance,
    require_account_id,
)
from crd.providers.ibm.provider import IbmCollectionContext

_SERVICE_NAME_PREFIX = "messagehub"


class EventStreamsInstanceCollector:
    """Collects Event Streams instances as `Resource`s with `resource_type="instance"`."""

    name = "ibm.event_streams.instance"
    service = "event_streams"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every Event Streams instance in the account."""
        require_account_id(context)
        instances = list_resource_instances_by_prefix(context, _SERVICE_NAME_PREFIX)
        return [self._normalize(instance, context) for instance in instances]

    def _normalize(self, instance: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_resource_instances` entry into a `Resource`."""
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="instance",
            resource_id=instance["guid"],
            name=instance.get("name"),
            native_id=instance["crn"],
            region=instance.get("region_id"),
            account=context.account,
            tags={},  # No inline tags on a Resource Controller instance - see TODO.md.
            metadata={
                "state": instance.get("state"),
                "resource_plan_id": instance.get("resource_plan_id"),
                "resource_group_id": instance.get("resource_group_id"),
                "created_at": instance.get("created_at"),
                "locked": instance.get("locked"),
            },
            provenance=provenance(self.name),
        )
