"""Shared helpers for IBM Cloud collectors.

Internal to the IBM provider package (leading underscore) - mirrors
`providers/azure/collectors/_util.py`. IBM Cloud resources returned by the
`ibm-vpc` SDK do not carry tags the way ARM resources do (see
`Resource` normalization in `network.py`/`vpc_instance.py`: `tags={}`
everywhere, best-effort per the plan - see module docstring there and
TODO.md), so unlike Azure's `_util.py` there is no tag-shape normalizer
here; what IBM's collectors share instead is provenance stamping, account-ID
validation, the regional VPC service URL, and the one Resource Controller
listing helper reused by every "generic resource instance" collector
(COS, Databases, Cloudant, Event Streams).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from ibm_platform_services import ResourceControllerV2
from ibm_platform_services.resource_controller_v2 import ResourceInstancesPager
from ibm_vpc import VpcV1

from crd.core.errors import ConfigurationError
from crd.core.models.resource import Provenance
from crd.providers.ibm.provider import IbmCollectionContext

COLLECTOR_VERSION = "0.1.0"
"""Bumped when a collector's normalization logic changes shape, not on every edit."""


def provenance(collector_name: str) -> Provenance:
    """Build a `Provenance` stamped with the current collection time."""
    return Provenance(
        collected_at=datetime.now(UTC),
        collector=collector_name,
        collector_version=COLLECTOR_VERSION,
    )


def require_account_id(context: IbmCollectionContext) -> str:
    """Narrow `context.account` (the IBM Cloud account ID) to `str`, failing
    clearly if unset.

    Every IAM/Resource-Controller/Usage-Reports call below requires an
    account ID to scope the request - mirrors Azure's
    `require_subscription_id` exactly, including why: a `None` here means
    the caller genuinely never configured one (`CRD_ACCOUNT` unset), and
    collectors call this instead of passing `context.account` straight into
    an SDK call both so the resulting `ConfigurationError` names the real
    problem, and because `context.account: str | None` doesn't satisfy the
    SDK methods' `account_id: str` parameter.
    """
    if context.account is None:
        raise ConfigurationError(
            "IBM Cloud discovery requires context.account (the account ID) to be set"
        )
    return context.account


def require_region(context: IbmCollectionContext) -> str:
    """Narrow `context.region` to `str`, failing clearly if unset.

    Only the `ibm-vpc`-backed collectors need this (see `vpc_service_url`) -
    the Resource-Controller/IAM/Usage-Reports-backed collectors never call
    it, since those APIs are account-wide.
    """
    if context.region is None:
        raise ConfigurationError(
            "IBM Cloud VPC discovery requires context.region (e.g. 'us-south') to be set"
        )
    return context.region


def vpc_service_url(region: str) -> str:
    """Build the region-specific `ibm-vpc` service URL.

    Unlike the Resource-Controller/IAM/Usage-Reports APIs below (all
    account-wide, one global endpoint), `ibm-vpc`'s VPC-family APIs are
    region-scoped: each region is a fully separate regional endpoint, the
    closest IBM analog to AWS's per-region `ec2` client construction. There
    is no "list every region" call the way Azure's ARM `list_all()`
    provides - a collector only sees the one region `context.region` names.
    """
    return f"https://{region}.iaas.cloud.ibm.com/v1"


def build_vpc_client(context: IbmCollectionContext) -> VpcV1:
    """Construct a region-scoped `VpcV1` client.

    Shared by every `ibm-vpc`-backed collector
    (`vpc_instance.py`/`network.py`/`load_balancer.py`) purely to avoid
    duplicating the two-step construct-then-`set_service_url` dance each of
    those would otherwise repeat - each collector still makes its own
    independent client instance and its own independent list call, per this
    codebase's per-collector-isolation convention.
    """
    client = VpcV1(authenticator=context.authenticator)
    client.set_service_url(vpc_service_url(require_region(context)))
    return client


def _service_name_from_crn(crn: str) -> str:
    """Extract the service-name segment from an IBM Cloud CRN.

    A CRN looks like `crn:v1:bluemix:public:<service-name>:<location>:a/
    <account>:<instance-id>::` - the service-name segment (index 4) is a
    stable, human-readable slug (`cloud-object-storage`,
    `databases-for-postgresql`, `cloudantnosqldb`, `messagehub`, ...).

    **Deviation from the plan**: the plan's mapping table described
    filtering by a "`resource_id` prefix". `ResourceInstance.resource_id` is
    not a human-readable string in the installed SDK/API - it is the
    resource's Global Catalog entry ID, an opaque GUID (e.g. COS's is
    `dff97f5c-bc5e-4455-b470-411c3edbe49c`), not something a family of
    services shares a prefix over. The CRN's service-name segment is the
    actual stable, prefix-matchable signal for "which IBM service is this
    instance" and is used here instead - documented the same way
    `AzureCostEnricher`'s `# type: ignore[call-overload]` documents its own
    SDK-mismatch workaround.
    """
    parts = crn.split(":")
    return parts[4] if len(parts) > 4 else ""


def list_resource_instances_by_prefix(
    context: IbmCollectionContext, prefix: str
) -> list[dict[str, Any]]:
    """List every Resource-Controller instance whose CRN service-name
    segment starts with `prefix`.

    The ONE shared Resource Controller listing+classification helper reused
    by `cos.py`/`databases.py`/`cloudant.py`/`event_streams.py` - each of
    those still makes its own independent call (per this codebase's
    existing per-collector-isolation convention: no cross-collector data
    sharing, no shared cache), just via this shared helper instead of each
    duplicating the pager/filter logic. `list_resource_instances` has no
    region parameter - Resource Controller is account-wide, not
    region-scoped (see `provider.py`'s docstring) - so every instance in
    the account is listed and then filtered client-side.
    """
    client = ResourceControllerV2(authenticator=context.authenticator)
    pager = ResourceInstancesPager(client=client)
    instances: Iterable[dict[str, Any]] = pager.get_all()
    return [
        instance
        for instance in instances
        if _service_name_from_crn(instance.get("crn", "")).startswith(prefix)
    ]
