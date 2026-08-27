"""IBM Cloud Databases collector - equivalent of `aws.rds.instance` /
`azure.sql.database`.

IBM's "Databases for X" family (PostgreSQL, MySQL, Redis, MongoDB, Elastic-
search, etc.) are each a distinct Resource Controller service, but every one
shares the `databases-for-` CRN service-name prefix - one collector across
the whole family, matching how AWS's `RdsInstanceCollector` covers every RDS
engine (including Aurora) as one collector rather than one per engine. The
specific engine is read from the CRN segment itself (`metadata["engine"]`),
not from a separate API call. See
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

_SERVICE_NAME_PREFIX = "databases-for-"


class DatabaseInstanceCollector:
    """Collects Databases-for-X instances as `Resource`s with `resource_type="instance"`."""

    name = "ibm.databases.instance"
    service = "databases"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every Databases-for-X instance in the account, across every engine."""
        require_account_id(context)
        instances = list_resource_instances_by_prefix(context, _SERVICE_NAME_PREFIX)
        return [self._normalize(instance, context) for instance in instances]

    def _normalize(self, instance: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_resource_instances` entry into a `Resource`."""
        crn = instance["crn"]
        engine = crn.split(":")[4].removeprefix(_SERVICE_NAME_PREFIX) if crn else None
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="instance",
            resource_id=instance["guid"],
            name=instance.get("name"),
            native_id=crn,
            region=instance.get("region_id"),
            account=context.account,
            tags={},  # No inline tags on a Resource Controller instance - see TODO.md.
            metadata={
                "engine": engine,
                "state": instance.get("state"),
                "resource_plan_id": instance.get("resource_plan_id"),
                "resource_group_id": instance.get("resource_group_id"),
                "created_at": instance.get("created_at"),
                "locked": instance.get("locked"),
            },
            provenance=provenance(self.name),
        )
