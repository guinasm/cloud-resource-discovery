"""Azure SQL Database collector - equivalent of `aws.rds.instance`.

Covers Azure SQL Database (logical servers + their databases) only. Azure
splits what RDS treats as one service across several distinct resource
types and APIs - Azure Database for PostgreSQL/MySQL/MariaDB flexible
servers use entirely different SDKs (`azure-mgmt-postgresqlflexibleservers`
etc.) and SQL Managed Instance is a third. Each would be its own collector
using the same pattern; not built here, mirroring how the AWS RDS collector
does not separately model the Aurora cluster resource - see TODO.md.

Databases are listed per logical server (`databases.list_by_server`) since
Azure has no subscription-wide "list all databases" call; the built-in
`master` system database is excluded, since it isn't user data.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.sql import SqlManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import (
    provenance,
    require_subscription_id,
    resource_group_from_id,
)
from crd.providers.azure.provider import AzureCollectionContext

_SYSTEM_DATABASE_NAMES = {"master"}


class SqlDatabaseCollector:
    """Collects Azure SQL databases as `Resource`s with `resource_type="database"`."""

    name = "azure.sql.database"
    service = "sql"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every user database on every SQL server in the subscription."""
        client = SqlManagementClient(context.credential, require_subscription_id(context))
        resources: list[Resource] = []
        for server in client.servers.list():
            resource_group = resource_group_from_id(server.id)
            if resource_group is None or server.name is None:
                continue
            for database in client.databases.list_by_server(resource_group, server.name):
                if database.name in _SYSTEM_DATABASE_NAMES:
                    continue
                resources.append(self._normalize(database, server, context))
        return resources

    def _normalize(self, database: Any, server: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `Database` entry (with its parent server) into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="database",
            resource_id=f"{server.name}/{database.name}",
            name=database.name,
            native_id=database.id,
            region=database.location,
            account=context.account,
            tags=database.tags or {},
            metadata={
                "server_name": server.name,
                "server_fqdn": server.fully_qualified_domain_name,
                "sku": database.sku.name if database.sku else None,
                "status": database.status,
                "max_size_bytes": database.max_size_bytes,
                "collation": database.collation,
            },
            provenance=provenance(self.name),
        )
