"""Azure implementation of the `DiscoveryProvider` contract.

`AzureCollectionContext` extends the core `CollectionContext` with the
Azure credential, so Azure collectors receive a ready-to-use credential
without any collector needing to build its own - mirrors
`providers/aws/provider.py`'s `AwsCollectionContext`. `account` carries the
Azure subscription ID (Azure's closest analog to an AWS account), set via
`CRD_ACCOUNT` the same as AWS.

Unlike AWS, Azure Resource Manager list operations are not region-scoped:
a `list_all()`-style call returns resources across every region in the
subscription in one set of requests. `context.region` is therefore not
used to scope requests the way it is for AWS collectors; each resource's
own `location` is read directly into `Resource.region` per item instead.

`credential` is typed `Any`, not `azure.core.credentials.TokenCredential`,
deliberately: that type is a `Protocol`, and pydantic's arbitrary-type
validation needs a real `isinstance()` check to succeed - the same
constraint that makes `AwsCollectionContext.session` a concrete
`boto3.Session` rather than a narrower type. Unlike `boto3.Session`,
whether `TokenCredential` is `@runtime_checkable` isn't safe to assume
without verifying against the installed `azure-core` version, so `Any`
avoids a validation failure that would break every Azure discovery run at
context construction, in exchange for a narrower type here.
"""

from __future__ import annotations

from typing import Any

from crd.core.contracts.collector import ResourceCollector
from crd.core.models.context import CollectionContext
from crd.providers.azure.session import build_credential


class AzureCollectionContext(CollectionContext):
    credential: Any


class AzureDiscoveryProvider:
    name = "azure"

    def __init__(self, collectors: list[ResourceCollector]) -> None:
        self._collectors = collectors

    def build_context(
        self, *, run_id: str, region: str | None, account: str | None
    ) -> AzureCollectionContext:
        return AzureCollectionContext(
            run_id=run_id,
            region=region,
            account=account,
            credential=build_credential(),
        )

    def build_collectors(self) -> list[ResourceCollector]:
        return list(self._collectors)
