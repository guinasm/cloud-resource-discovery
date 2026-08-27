"""IBM Cloud Object Storage collector - equivalent of `aws.s3.bucket` /
`azure.storage.storage_account`.

Collected at the **instance** level (a COS service instance, the unit
`list_resource_instances` returns), not the per-bucket level - the closer
analog is Azure's Storage Account (an account can hold many blob
containers; a COS instance can hold many buckets), not AWS's per-bucket S3
collector. No per-bucket enumeration is done, for the same reason Azure's
`StorageAccountCollector` stops at the account: the instance, not the
bucket, is the addressable/taggable/billable unit in IBM's Resource
Controller model. See `collectors/_util.py::list_resource_instances_by_prefix`
for how "which resource instances are COS" is determined.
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

_SERVICE_NAME_PREFIX = "cloud-object-storage"


class CosInstanceCollector:
    """Collects COS instances as `Resource`s with `resource_type="instance"`."""

    name = "ibm.cos.instance"
    service = "cos"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every COS instance in the account."""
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
            # COS instances aren't zone/region-bound the way VPC resources
            # are - `region_id` is the instance's own location, read
            # per-item rather than from `context.region` (unused here; see
            # provider.py's docstring).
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
