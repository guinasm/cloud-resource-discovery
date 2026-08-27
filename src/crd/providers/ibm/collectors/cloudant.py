"""IBM Cloudant collector - equivalent of `aws.dynamodb.table` /
`azure.cosmosdb.database_account`.

Collected at the Cloudant **instance** level via Resource Controller, not
per-database - mirroring Cosmos DB's account-level collection (a Cloudant
instance, like a Cosmos DB account, can hold many logical databases; no
per-database enumeration is done here). See
`collectors/_util.py::list_resource_instances_by_prefix`.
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

_SERVICE_NAME_PREFIX = "cloudantnosqldb"


class CloudantInstanceCollector:
    """Collects Cloudant instances as `Resource`s with `resource_type="instance"`."""

    name = "ibm.cloudant.instance"
    service = "cloudant"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every Cloudant instance in the account."""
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
