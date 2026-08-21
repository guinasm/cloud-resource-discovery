"""Azure Cosmos DB collector - equivalent of `aws.dynamodb.table`.

Collected at the database-account level (`kind="GlobalDocumentDB"` for the
NoSQL/DynamoDB-shaped API), not per-container - the account is Cosmos DB's
addressable/taggable/billable unit, the same reasoning as the S3 bucket
and Storage Account collectors stopping at their own resource level rather
than enumerating what's inside.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.cosmosdb import CosmosDBManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import provenance, require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext


class CosmosDbAccountCollector:
    """Collects Cosmos DB accounts as `Resource`s with `resource_type="database_account"`."""

    name = "azure.cosmosdb.database_account"
    service = "cosmosdb"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every Cosmos DB account visible to the credential, across all regions."""
        client = CosmosDBManagementClient(context.credential, require_subscription_id(context))
        return [self._normalize(account, context) for account in client.database_accounts.list()]

    def _normalize(self, account: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `DatabaseAccountGetResults` entry into a `Resource`."""
        read_regions = [loc.location_name for loc in (account.read_locations or [])]
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="database_account",
            resource_id=account.name,
            name=account.name,
            native_id=account.id,
            region=account.location,
            account=context.account,
            tags=account.tags or {},
            metadata={
                "kind": account.kind,
                "provisioning_state": account.provisioning_state,
                "enable_free_tier": account.enable_free_tier,
                "document_endpoint": account.document_endpoint,
                "read_regions": read_regions,
            },
            provenance=provenance(self.name),
        )
