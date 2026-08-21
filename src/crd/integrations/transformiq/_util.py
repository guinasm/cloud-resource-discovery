"""Shared helpers for `RunResult`-to-TransformIQ-payload translation.

`RunResult` carries no top-level account/region scope (it's the outcome of a
run, not the `DiscoveryRequest` that started it) - both the HTTP exporter
(`exporter.py`) and the spreadsheet exporter (`spreadsheet.py`) need the same
account/region inference over the collected evidence, so it lives here once
rather than duplicated per transport.
"""

from __future__ import annotations

from typing import Any


def infer_account(resources: list[dict[str, Any]]) -> str | None:
    """Return the first non-null `account` seen across `resources`, or
    `None` if none carry one."""
    for resource in resources:
        account = resource.get("account")
        if account:
            return str(account)
    return None


def infer_regions(resources: list[dict[str, Any]]) -> list[str]:
    """Return the sorted, deduplicated set of non-null `region`s across
    `resources`."""
    return sorted({resource["region"] for resource in resources if resource.get("region")})
