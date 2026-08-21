"""Shared helpers for Azure collectors.

Internal to the Azure provider package (leading underscore) - mirrors
`providers/aws/collectors/_util.py`. Unlike AWS, ARM resources already
carry tags as a plain `dict[str, str] | None` (`resource.tags`), so there
is no `[{"Key": ..., "Value": ...}]` list to normalize the way EC2/RDS/IAM
required on the AWS side.
"""

from __future__ import annotations

from datetime import UTC, datetime

from crd.core.errors import ConfigurationError
from crd.core.models.resource import Provenance
from crd.providers.azure.provider import AzureCollectionContext

COLLECTOR_VERSION = "0.1.0"
"""Bumped when a collector's normalization logic changes shape, not on every edit."""


def provenance(collector_name: str) -> Provenance:
    """Build a `Provenance` stamped with the current collection time."""
    return Provenance(
        collected_at=datetime.now(UTC),
        collector=collector_name,
        collector_version=COLLECTOR_VERSION,
    )


def require_subscription_id(context: AzureCollectionContext) -> str:
    """Narrow `context.account` (the subscription ID) to `str`, failing clearly if unset.

    Every Azure SDK management client requires a subscription ID to
    construct - unlike AWS, where a missing region/account can sometimes
    fall back to a default, Azure has no equivalent, so a `None` here means
    the caller genuinely never configured one (e.g. `CRD_ACCOUNT` unset).
    Collectors call this instead of passing `context.account` straight into
    a client constructor both so the resulting `ConfigurationError` names
    the real problem, and because `context.account: str | None` doesn't
    satisfy the SDK clients' `subscription_id: str` parameter.
    """
    if context.account is None:
        raise ConfigurationError(
            "Azure discovery requires context.account (the subscription ID) to be set"
        )
    return context.account


def resource_group_from_id(resource_id: str | None) -> str | None:
    """Extract the resource group name out of a full ARM resource ID.

    ARM IDs look like
    `/subscriptions/{sub}/resourceGroups/{rg}/providers/{ns}/{type}/{name}`.
    Several SDK calls (e.g. `role_definitions.list`, some `list_all`
    responses) only give the resource's `id`, not a separate resource-group
    field - collectors that need the group parse it from here rather than
    each duplicating the split/index logic. Accepts `None` because the SDK
    stubs type `.id` itself as optional even though a listed resource
    always has one in practice; returns `None` right back rather than
    raising, consistent with returning `None` on any other unparseable id.
    """
    if resource_id is None:
        return None
    parts = resource_id.split("/")
    try:
        return parts[parts.index("resourceGroups") + 1]
    except (ValueError, IndexError):
        return None
