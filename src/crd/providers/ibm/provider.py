"""IBM Cloud implementation of the `DiscoveryProvider` contract.

`IbmCollectionContext` extends the core `CollectionContext` with the IAM
authenticator, so IBM collectors receive a ready-to-use authenticator
without any collector needing to build its own - mirrors
`providers/azure/provider.py`'s `AzureCollectionContext`. `account` carries
the IBM Cloud account ID (IBM's closest analog to an AWS account / Azure
subscription), set via `CRD_ACCOUNT` the same as AWS/Azure.

`authenticator` is typed `Any`, not
`ibm_cloud_sdk_core.authenticators.Authenticator`, for the same documented
reason `AzureCollectionContext.credential` is: `Authenticator` isn't safe to
assume `@runtime_checkable` without verifying the installed
`ibm-cloud-sdk-core` version, and guessing wrong would break pydantic's
arbitrary-type validation for every IBM discovery run at context
construction time - the same narrower-typing tradeoff, accepted for the
same reason.

`context.region` is used only by the `ibm-vpc`-backed collectors (VPC,
subnet, security group, instance, load balancer), which must target a
region-specific service URL (`https://{region}.iaas.cloud.ibm.com/v1` - see
`collectors/_util.py::vpc_service_url`) the same way AWS's `ec2` client is
constructed per-region. The Resource-Controller-backed collectors (COS,
Databases, Cloudant, Event Streams) are account-wide, not region-scoped -
`list_resource_instances` has no region parameter at all - mirroring how
Azure's ARM `list_all()` isn't region-scoped either; each of those
collectors reads a resource's own `region_id` into `Resource.region`
per-item instead, exactly as Azure reads each resource's own `location`.
"""

from __future__ import annotations

from typing import Any

from crd.core.contracts.collector import ResourceCollector
from crd.core.models.context import CollectionContext
from crd.providers.ibm.session import build_authenticator


class IbmCollectionContext(CollectionContext):
    authenticator: Any


class IbmDiscoveryProvider:
    name = "ibm"

    def __init__(self, collectors: list[ResourceCollector]) -> None:
        self._collectors = collectors

    def build_context(
        self, *, run_id: str, region: str | None, account: str | None
    ) -> IbmCollectionContext:
        return IbmCollectionContext(
            run_id=run_id,
            region=region,
            account=account,
            authenticator=build_authenticator(),
        )

    def build_collectors(self) -> list[ResourceCollector]:
        return list(self._collectors)
