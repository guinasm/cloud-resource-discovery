"""Azure Load Balancer collector - equivalent of `aws.elb.load_balancer`.

Covers Azure Load Balancer (L4, the direct NLB analog) only. Application
Gateway (L7, the ALB analog) is a distinct resource type and API
(`azure-mgmt-network`'s `application_gateways` operations, same client but
a different model) - not covered here, mirroring how the AWS ELB collector
excludes Classic Load Balancers. See TODO.md.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.network import NetworkManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import provenance, require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext


class LoadBalancerCollector:
    """Collects Load Balancers as `Resource`s with `resource_type="load_balancer"`."""

    name = "azure.network.load_balancer"
    service = "network"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every Load Balancer visible to the credential, across all regions."""
        client = NetworkManagementClient(context.credential, require_subscription_id(context))
        return [self._normalize(lb, context) for lb in client.load_balancers.list_all()]

    def _normalize(self, lb: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `LoadBalancer` entry into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="load_balancer",
            resource_id=lb.name,
            name=lb.name,
            native_id=lb.id,
            region=lb.location,
            account=context.account,
            tags=lb.tags or {},
            metadata={
                "sku": lb.sku.name if lb.sku else None,
                "frontend_ip_count": len(lb.frontend_ip_configurations or []),
                "backend_pool_count": len(lb.backend_address_pools or []),
                "provisioning_state": lb.provisioning_state,
            },
            provenance=provenance(self.name),
        )
