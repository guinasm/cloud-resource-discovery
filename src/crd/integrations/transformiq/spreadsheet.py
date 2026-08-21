"""Builds the XLSX workbook CRD writes as a default, always-on snapshot of
every discovery run - a second, offline transport for the same evidence
`TransformIQHttpExporter` pushes over HTTP, for engagements that cannot
reach TransformIQ's ingestion API at all (closed network, no outbound HTTPS
allowed for a Lambda).

Implements `docs/TRANSFORMIQ-SPREADSHEET-CONTRACT.md` exactly - that
document, written from the TransformIQ side, is the frozen, cross-repo
contract for this workbook's shape. Do not change a field/column name or
sheet layout here without updating that document first; TransformIQ's
ingestion parser is written against it verbatim.

This module only builds bytes; it does not decide where they go. See
`docs/ADR-007-spreadsheet-export-default.md` and
`providers/aws/spreadsheet_exporter.py` for the "upload the bytes"
provider-specific half.
"""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any

from openpyxl import Workbook

from crd.core.models.run import RunResult
from crd.integrations.transformiq._util import infer_account, infer_regions

_SCHEMA_VERSION = "1.0"

_RUN_SHEET_NAME = "Run"
_RESOURCES_SHEET_NAME = "Resources"

_RESOURCES_HEADER = [
    "service",
    "resource_type",
    "resource_id",
    "native_id",
    "name",
    "region",
    "account",
    "tags_json",
    "metadata_json",
    "relationships_json",
    "cost_json",
    "provenance_json",
]


def build_workbook_bytes(result: RunResult) -> bytes:
    """Serialize `result` into the two-sheet workbook
    `docs/TRANSFORMIQ-SPREADSHEET-CONTRACT.md` §2/§3 defines, returned as
    the raw XLSX bytes ready to hand to a storage client."""
    workbook = _build_workbook(result)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _build_workbook(result: RunResult) -> Workbook:
    # A single dump, sliced into both sheets below - no separate translation
    # layer, mirroring `TransformIQHttpExporter._export`'s existing pattern.
    dumped = result.model_dump(mode="json")

    workbook = Workbook()
    run_sheet = workbook.active
    assert run_sheet is not None  # a fresh Workbook always has an active sheet
    run_sheet.title = _RUN_SHEET_NAME
    _write_run_sheet(run_sheet, dumped)

    resources_sheet = workbook.create_sheet(_RESOURCES_SHEET_NAME)
    _write_resources_sheet(resources_sheet, dumped["resources"])

    return workbook


def _write_run_sheet(sheet: Any, dumped: dict[str, Any]) -> None:
    resources: list[dict[str, Any]] = dumped["resources"]
    outcomes: list[dict[str, Any]] = dumped["outcomes"]

    sheet.append(["field", "value"])
    fields: list[tuple[str, Any]] = [
        ("schema_version", _SCHEMA_VERSION),
        ("run_id", dumped["run_id"]),
        ("provider", dumped["provider"]),
        ("account", infer_account(resources)),
        ("regions", json.dumps(infer_regions(resources))),
        ("collectors", json.dumps([outcome["collector"] for outcome in outcomes])),
        ("started_at", dumped["started_at"]),
        ("completed_at", dumped["completed_at"]),
        ("outcomes", json.dumps(outcomes)),
    ]
    for field, value in fields:
        sheet.append([field, value])


def _write_resources_sheet(sheet: Any, resources: list[dict[str, Any]]) -> None:
    sheet.append(list(_RESOURCES_HEADER))
    for resource in resources:
        cost = resource.get("cost")
        provenance = resource.get("provenance")
        sheet.append(
            [
                resource["service"],
                resource["resource_type"],
                resource["resource_id"],
                resource["native_id"],
                resource.get("name"),
                resource.get("region"),
                resource.get("account"),
                json.dumps(resource["tags"]),
                json.dumps(resource["metadata"]),
                json.dumps(resource["relationships"]),
                json.dumps(cost) if cost is not None else None,
                json.dumps(provenance) if provenance is not None else None,
            ]
        )
