"""Shared helpers for Azure collectors.

Internal to the Azure provider package (leading underscore) - mirrors
`providers/aws/collectors/_util.py`. Unlike AWS, ARM resources already
carry tags as a plain `dict[str, str] | None` (`resource.tags`), so there
is no `[{"Key": ..., "Value": ...}]` list to normalize the way EC2/RDS/IAM
required on the AWS side.
"""

from __future__ import annotations

from datetime import UTC, datetime

from crd.core.models.resource import Provenance

COLLECTOR_VERSION = "0.1.0"
"""Bumped when a collector's normalization logic changes shape, not on every edit."""


def provenance(collector_name: str) -> Provenance:
    """Build a `Provenance` stamped with the current collection time."""
    return Provenance(
        collected_at=datetime.now(UTC),
        collector=collector_name,
        collector_version=COLLECTOR_VERSION,
    )


def resource_group_from_id(resource_id: str) -> str | None:
    """Extract the resource group name out of a full ARM resource ID.

    ARM IDs look like
    `/subscriptions/{sub}/resourceGroups/{rg}/providers/{ns}/{type}/{name}`.
    Several SDK calls (e.g. `role_definitions.list`, some `list_all`
    responses) only give the resource's `id`, not a separate resource-group
    field - collectors that need the group parse it from here rather than
    each duplicating the split/index logic.
    """
    parts = resource_id.split("/")
    try:
        return parts[parts.index("resourceGroups") + 1]
    except (ValueError, IndexError):
        return None
