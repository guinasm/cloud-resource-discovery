"""IAM collectors: roles, users, and customer-managed policies.

IAM is a global service - no `region_name` is passed to its client, and
`Resource.region` is left `None` for everything it returns. Three small,
independent collectors (mirroring `network.py`'s pattern) rather than one
big "IAM" collector, per ADR-002.

`IamPolicyCollector` only collects customer-managed policies
(`Scope="Local"`); the ~1,500+ AWS-managed policies are not account
inventory and would dwarf every other collector's output for no discovery
value.

None of these resources have a direct AWS charge, so `CostEnricher` never
touches them.
"""

from __future__ import annotations

from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import isoformat, key_value_tags, provenance
from crd.providers.aws.provider import AwsCollectionContext


class IamRoleCollector:
    """Collects IAM roles as `Resource`s with `resource_type="role"`."""

    name = "aws.iam.role"
    service = "iam"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every IAM role in the account, with its tags."""
        client = context.session.client("iam")
        resources: list[Resource] = []
        paginator = client.get_paginator("list_roles")
        for page in paginator.paginate():
            for role in page.get("Roles", []):
                resources.append(self._normalize(role, client, context))
        return resources

    def _normalize(
        self, role: dict[str, Any], client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Map one raw `list_roles` entry into a `Resource`, fetching its tags."""
        role_name = role["RoleName"]
        tags = key_value_tags(client.list_role_tags(RoleName=role_name).get("Tags", []))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="role",
            resource_id=role_name,
            name=role_name,
            native_id=role["Arn"],
            region=None,
            account=context.account,
            tags=tags,
            metadata={
                "path": role.get("Path"),
                "create_date": isoformat(role.get("CreateDate")),
                "max_session_duration": role.get("MaxSessionDuration"),
            },
            provenance=provenance(self.name),
        )


class IamUserCollector:
    """Collects IAM users as `Resource`s with `resource_type="user"`."""

    name = "aws.iam.user"
    service = "iam"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every IAM user in the account, with its tags."""
        client = context.session.client("iam")
        resources: list[Resource] = []
        paginator = client.get_paginator("list_users")
        for page in paginator.paginate():
            for user in page.get("Users", []):
                resources.append(self._normalize(user, client, context))
        return resources

    def _normalize(
        self, user: dict[str, Any], client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Map one raw `list_users` entry into a `Resource`, fetching its tags."""
        user_name = user["UserName"]
        tags = key_value_tags(client.list_user_tags(UserName=user_name).get("Tags", []))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="user",
            resource_id=user_name,
            name=user_name,
            native_id=user["Arn"],
            region=None,
            account=context.account,
            tags=tags,
            metadata={
                "path": user.get("Path"),
                "create_date": isoformat(user.get("CreateDate")),
                "password_last_used": isoformat(user.get("PasswordLastUsed")),
            },
            provenance=provenance(self.name),
        )


class IamPolicyCollector:
    """Collects customer-managed IAM policies as `Resource`s (`resource_type="policy"`)."""

    name = "aws.iam.policy"
    service = "iam"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every customer-managed (non-AWS) IAM policy, with its tags."""
        client = context.session.client("iam")
        resources: list[Resource] = []
        paginator = client.get_paginator("list_policies")
        for page in paginator.paginate(Scope="Local"):
            for policy in page.get("Policies", []):
                resources.append(self._normalize(policy, client, context))
        return resources

    def _normalize(
        self, policy: dict[str, Any], client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Map one raw `list_policies` entry into a `Resource`, fetching its tags."""
        policy_arn = policy["Arn"]
        tags = key_value_tags(client.list_policy_tags(PolicyArn=policy_arn).get("Tags", []))
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="policy",
            resource_id=policy["PolicyName"],
            name=policy["PolicyName"],
            native_id=policy_arn,
            region=None,
            account=context.account,
            tags=tags,
            metadata={
                "path": policy.get("Path"),
                "default_version_id": policy.get("DefaultVersionId"),
                "attachment_count": policy.get("AttachmentCount"),
                "create_date": isoformat(policy.get("CreateDate")),
            },
            provenance=provenance(self.name),
        )
