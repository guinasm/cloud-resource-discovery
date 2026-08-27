"""IBM VPC Load Balancer collector - equivalent of `aws.elb.load_balancer` /
`azure.network.load_balancer`.

IBM's `ibm-vpc` API has a single Load Balancer resource type (no
L4/L7-Application-Gateway split the way Azure does) - it covers both
network and application load balancing via `is_public`/`profile`, so unlike
the AWS and Azure collectors there is no "which variant is out of scope"
carve-out to document here.
"""

from __future__ import annotations

from typing import Any

from ibm_vpc.vpc_v1 import LoadBalancersPager

from crd.core.models.resource import Resource
from crd.providers.ibm.collectors._util import build_vpc_client, provenance
from crd.providers.ibm.provider import IbmCollectionContext


class LoadBalancerCollector:
    """Collects Load Balancers as `Resource`s with `resource_type="load_balancer"`."""

    name = "ibm.vpc.load_balancer"
    service = "vpc"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every Load Balancer in `context.region`."""
        client = build_vpc_client(context)
        pager = LoadBalancersPager(client=client)
        return [self._normalize(lb, context) for lb in pager.get_all()]

    def _normalize(self, lb: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_load_balancers` entry into a `Resource`."""
        profile_ref = lb.get("profile") or {}
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="load_balancer",
            resource_id=lb["id"],
            name=lb.get("name"),
            native_id=lb["crn"],
            region=context.region,
            account=context.account,
            tags={},  # Best-effort - see TODO.md.
            metadata={
                "is_public": lb.get("is_public"),
                "operating_status": lb.get("operating_status"),
                "provisioning_status": lb.get("provisioning_status"),
                "hostname": lb.get("hostname"),
                "profile": profile_ref.get("name"),
                "listener_count": len(lb.get("listeners") or []),
                "pool_count": len(lb.get("pools") or []),
                "subnet_count": len(lb.get("subnets") or []),
                "resource_group_id": (lb.get("resource_group") or {}).get("id"),
            },
            provenance=provenance(self.name),
        )
