"""Azure Storage Account collector - equivalent of `aws.s3.bucket`.

The Storage Account, not the blob container, is the addressable/taggable/
billable unit in ARM, so it is the collection level here - a single
account can hold many blob containers, the way an S3 bucket holds objects.
No per-container enumeration is done, mirroring how the S3 collector stops
at the bucket and doesn't enumerate objects.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.storage import StorageManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import provenance, require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext


class StorageAccountCollector:
    """Collects Storage Accounts as `Resource`s with `resource_type="storage_account"`."""

    name = "azure.storage.storage_account"
    service = "storage"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every Storage Account visible to the credential, across all regions."""
        client = StorageManagementClient(context.credential, require_subscription_id(context))
        return [self._normalize(account, context) for account in client.storage_accounts.list()]

    def _normalize(self, account: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `StorageAccount` entry into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="storage_account",
            resource_id=account.name,
            name=account.name,
            native_id=account.id,
            region=account.location,
            account=context.account,
            tags=account.tags or {},
            metadata={
                "sku": account.sku.name if account.sku else None,
                "kind": account.kind,
                "access_tier": account.access_tier,
                "allow_blob_public_access": account.allow_blob_public_access,
                "provisioning_state": account.provisioning_state,
                "primary_blob_endpoint": (
                    account.primary_endpoints.blob if account.primary_endpoints else None
                ),
            },
            provenance=provenance(self.name),
        )
