"""Azure Function App collector - equivalent of `aws.lambda.function`.

`WebSiteManagementClient.web_apps.list()` returns every Microsoft.Web/sites
resource in the subscription - both ordinary App Service web apps and
Function Apps share this one API. Filtered to `kind` containing
"functionapp" so this collector's scope matches Lambda's (functions only,
not general App Service hosting).
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.web import WebSiteManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import provenance, require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext


class FunctionAppCollector:
    """Collects Function Apps as `Resource`s with `resource_type="function_app"`."""

    name = "azure.web.function_app"
    service = "web"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every Function App visible to the credential, across all regions."""
        client = WebSiteManagementClient(context.credential, require_subscription_id(context))
        return [
            self._normalize(site, context)
            for site in client.web_apps.list()
            if "functionapp" in (site.kind or "")
        ]

    def _normalize(self, site: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `Site` entry into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="function_app",
            resource_id=site.name,
            name=site.name,
            native_id=site.id,
            region=site.location,
            account=context.account,
            tags=site.tags or {},
            metadata={
                "kind": site.kind,
                "state": site.state,
                "https_only": site.https_only,
                "default_host_name": site.default_host_name,
            },
            provenance=provenance(self.name),
        )
