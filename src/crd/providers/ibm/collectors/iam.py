"""IBM IAM collectors: access groups, service IDs, and policies - IBM's
three-part equivalent of `aws.iam.role` / `aws.iam.user` / `aws.iam.policy`
(mirrors `providers/aws/collectors/iam.py`'s 3-collectors-in-one-file shape).

IBM's access-control model maps onto AWS's a little differently than Azure's
RBAC/Entra split does, but still cleanly:

- `AccessGroupCollector` (`ibm.iam.access_group`) - the closest analog to
  `aws.iam.role`: a named bundle of policies that IAM identities can be
  added to, the unit access is actually granted through.
- `ServiceIdCollector` (`ibm.iam.service_id`) - the closest analog to
  `aws.iam.user`: a non-person identity applications authenticate as, the
  same role a "user" plays for AWS's collector (a *human* IAM user has no
  IBM Cloud "list all users in the account" API at all - IBMid federation
  means account membership, not an account-scoped listable resource the
  way AWS IAM users are; out of scope here for the same reason Azure's
  Entra ID users/groups are, see docs/ADR-008-ibm-cloud-provider.md).
- `PolicyCollector` (`ibm.iam.policy`) - every account policy, unlike
  `aws.iam.policy`'s customer-managed-only filter: IBM has no
  "~1,500+ AWS-managed policies" equivalent flooding the listing, so no
  scope filter is needed here.

Global services - `Resource.region` is `None` for everything these return,
the same as AWS's IAM collectors.
"""

from __future__ import annotations

from typing import Any

from ibm_cloud_sdk_core import get_query_param
from ibm_platform_services import IamAccessGroupsV2, IamIdentityV1, IamPolicyManagementV1
from ibm_platform_services.iam_access_groups_v2 import AccessGroupsPager
from ibm_platform_services.iam_policy_management_v1 import PoliciesPager

from crd.core.models.resource import Resource
from crd.providers.ibm.collectors._util import provenance, require_account_id
from crd.providers.ibm.provider import IbmCollectionContext


class AccessGroupCollector:
    """Collects IAM access groups as `Resource`s with `resource_type="access_group"`."""

    name = "ibm.iam.access_group"
    service = "iam"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every access group in the account."""
        account_id = require_account_id(context)
        client = IamAccessGroupsV2(authenticator=context.authenticator)
        pager = AccessGroupsPager(client=client, account_id=account_id)
        return [self._normalize(group, context) for group in pager.get_all()]

    def _normalize(self, group: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_access_groups` entry into a `Resource`."""
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="access_group",
            resource_id=group["id"],
            name=group.get("name"),
            native_id=group.get("href") or group["id"],
            region=None,
            account=context.account,
            tags={},
            metadata={
                "description": group.get("description"),
                "is_federated": group.get("is_federated"),
                "created_at": group.get("created_at"),
            },
            provenance=provenance(self.name),
        )


class ServiceIdCollector:
    """Collects service IDs as `Resource`s with `resource_type="service_id"`."""

    name = "ibm.iam.service_id"
    service = "iam"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every service ID in the account.

        `IamIdentityV1` has no generated `*Pager` helper for
        `list_service_ids` (unlike access groups/policies) - paginated by
        hand instead, following the same `pagetoken`/`next` cursor
        convention the generated pagers implement, per `list_service_ids`'s
        own documented pagination contract.
        """
        account_id = require_account_id(context)
        client = IamIdentityV1(authenticator=context.authenticator)
        resources: list[Resource] = []
        pagetoken: str | None = None
        while True:
            response = client.list_service_ids(
                account_id=account_id, pagetoken=pagetoken
            ).get_result()
            for service_id in response.get("serviceids", []):
                resources.append(self._normalize(service_id, context))
            next_url = response.get("next")
            if not next_url:
                break
            pagetoken = get_query_param(next_url, "pagetoken")
            if not pagetoken:
                break
        return resources

    def _normalize(self, service_id: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_service_ids` entry into a `Resource`."""
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="service_id",
            resource_id=service_id["id"],
            name=service_id.get("name"),
            native_id=service_id["crn"],
            region=None,
            account=context.account,
            tags={},
            metadata={
                "description": service_id.get("description"),
                "group_id": service_id.get("group_id"),
                "locked": service_id.get("locked"),
                "created_at": service_id.get("created_at"),
            },
            provenance=provenance(self.name),
        )


class PolicyCollector:
    """Collects IAM policies as `Resource`s with `resource_type="policy"`."""

    name = "ibm.iam.policy"
    service = "iam"

    def collect(self, context: IbmCollectionContext) -> list[Resource]:
        """Return every IAM policy in the account."""
        account_id = require_account_id(context)
        client = IamPolicyManagementV1(authenticator=context.authenticator)
        pager = PoliciesPager(client=client, account_id=account_id)
        return [self._normalize(policy, context) for policy in pager.get_all()]

    def _normalize(self, policy: dict[str, Any], context: IbmCollectionContext) -> Resource:
        """Map one raw `list_policies` entry into a `Resource`."""
        roles = policy.get("roles") or []
        subjects = policy.get("subjects") or []
        resources = policy.get("resources") or []
        return Resource(
            provider="ibm",
            service=self.service,
            resource_type="policy",
            resource_id=policy["id"],
            name=None,  # Policies are identified by id/type, not a human name.
            native_id=policy.get("href") or policy["id"],
            region=None,
            account=context.account,
            tags={},
            metadata={
                "type": policy.get("type"),
                "state": policy.get("state"),
                "role_ids": [role.get("role_id") for role in roles],
                "subject_count": len(subjects),
                "resource_count": len(resources),
                "created_at": policy.get("created_at"),
            },
            provenance=provenance(self.name),
        )
