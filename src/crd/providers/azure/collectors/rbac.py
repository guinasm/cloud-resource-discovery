"""Azure RBAC collectors: custom role definitions and role assignments -
partial equivalent of `aws.iam.role` / `aws.iam.user` / `aws.iam.policy`.

Azure's access-control model splits across two different APIs that AWS's
IAM does not: Azure RBAC (`azure-mgmt-authorization`, used here) governs
*what a principal can do*, entirely within Azure Resource Manager's data
plane; *who the principal is* (users, groups, service principals) lives in
Microsoft Entra ID, reachable only through Microsoft Graph - a separate API
with its own auth scope, not an ARM resource provider at all. Collecting
Entra ID users/groups would need a second credential scope and permission
grant beyond this provider's ARM `Reader`-equivalent role; it is
deliberately out of scope here, not an oversight - see TODO.md.

What *is* collected:
- `RoleDefinitionCollector`: custom role definitions only (`role_type ==
  "CustomRole"`), mirroring `aws.iam.policy`'s exclusion of AWS's ~1,500+
  managed policies - Azure's ~400+ built-in roles are equally not account
  inventory.
- `RoleAssignmentCollector`: which principal has which role on which scope
  - the closest ARM-native analog to `aws.iam.role`'s "who can assume
  this."  `principal_id` is a Graph object ID; resolving it to a human
  name would again require Graph.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.authorization import AuthorizationManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import (
    provenance,
    require_subscription_id,
    resource_group_from_id,
)
from crd.providers.azure.provider import AzureCollectionContext


class RoleDefinitionCollector:
    """Collects custom RBAC role definitions as `Resource`s (`resource_type="role_definition"`)."""

    name = "azure.authorization.role_definition"
    service = "authorization"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every custom (non-built-in) role definition in the subscription."""
        client = AuthorizationManagementClient(context.credential, require_subscription_id(context))
        scope = f"/subscriptions/{context.account}"
        definitions = client.role_definitions.list(scope, filter="type eq 'CustomRole'")
        return [self._normalize(d, context) for d in definitions]

    def _normalize(self, definition: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `RoleDefinition` entry into a `Resource`."""
        permissions = definition.permissions or []
        actions = [action for p in permissions for action in (p.actions or [])]
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="role_definition",
            resource_id=definition.name,  # a GUID - ARM has no human-readable id here.
            name=definition.role_name,
            native_id=definition.id,
            region=None,  # RBAC is a global (subscription-scoped) construct, not regional.
            account=context.account,
            tags={},  # Role definitions are not taggable in ARM.
            metadata={
                "description": definition.description,
                "role_type": definition.role_type,
                "action_count": len(actions),
                "assignable_scopes": definition.assignable_scopes,
            },
            provenance=provenance(self.name),
        )


class RoleAssignmentCollector:
    """Collects RBAC role assignments as `Resource`s (`resource_type="role_assignment"`)."""

    name = "azure.authorization.role_assignment"
    service = "authorization"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every role assignment in the subscription."""
        client = AuthorizationManagementClient(context.credential, require_subscription_id(context))
        return [
            self._normalize(a, context) for a in client.role_assignments.list_for_subscription()
        ]

    def _normalize(self, assignment: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `RoleAssignment` entry into a `Resource`."""
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="role_assignment",
            resource_id=assignment.name,  # a GUID.
            name=None,  # No human-readable name without a Graph lookup on principal_id.
            native_id=assignment.id,
            region=None,
            account=context.account,
            tags={},
            metadata={
                "scope": assignment.scope,
                "role_definition_id": assignment.role_definition_id,
                "principal_id": assignment.principal_id,
                "principal_type": assignment.principal_type,
                "resource_group": resource_group_from_id(assignment.scope or ""),
            },
            provenance=provenance(self.name),
        )
