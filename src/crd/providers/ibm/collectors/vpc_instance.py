"""IBM VPC instance collector - equivalent of `aws.ec2.instance` /
`azure.compute.virtual_machine`.

`ibm-vpc`'s generated SDK returns raw `dict` results (via `DetailedResponse
.get_result()`), not typed model objects the way `azure-mgmt-*` does, so
normalization here reads plain dict keys rather than attributes. Pagination
uses the SDK's own `InstancesPager` (`.get_all()`), IBM's documented,
generated helper for the `start`/`next.href` cursor pattern every
`ibm-vpc`/`ibm-platform-services` list operation uses - preferred over
hand-rolling the cursor loop.
"""

from __future__ import annotations

from typing import Any

from ibm_vpc.vpc_v1 import InstancesPager

from crd.core.models.resource import Resource
from crd.providers.ibm.collectors._util import build_vpc_client, provenance
from crd.providers.ibm.provider import IbmCollectionContext


class VpcInstanceCollector:
    """Collects VPC instances as `Resource`s with `resource_type="instance"`."""

    name = "ibm.vpc.instance"
    service = "vpc"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every VPC instance in `context.region`."""
        client = build_vpc_client(context)
        pager = InstancesPager(client=client)
        return [self._normalize(instance, context) for instance in pager.get_all()]

    def _normalize(self, instance: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_instances` entry into a `Resource`."""
        vpc_ref = instance.get("vpc") or {}
        zone_ref = instance.get("zone") or {}
        profile_ref = instance.get("profile") or {}
        vcpu = instance.get("vcpu") or {}
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="instance",
            resource_id=instance["id"],
            name=instance.get("name"),
            native_id=instance["crn"],
            region=context.region,
            account=context.account,
            # Best-effort: the `ibm-vpc` SDK's instance payload carries no
            # tags field to read inline - see TODO.md.
            tags={},
            metadata={
                "status": instance.get("status"),
                "profile": profile_ref.get("name"),
                "vpc_id": vpc_ref.get("id"),
                "vpc_name": vpc_ref.get("name"),
                "zone": zone_ref.get("name"),
                "memory": instance.get("memory"),
                "vcpu_count": vcpu.get("count"),
                "bandwidth": instance.get("bandwidth"),
                "resource_group_id": (instance.get("resource_group") or {}).get("id"),
            },
            provenance=provenance(self.name),
        )
