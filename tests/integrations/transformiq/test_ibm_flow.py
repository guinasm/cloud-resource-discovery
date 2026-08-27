"""The flow proof requested for IBM Cloud, the third provider: a `RunResult`
built from IBM-shaped `Resource`s flows through `build_workbook_bytes` and
`TransformIQHttpExporter`'s payload-building **without any code change to
either module** - the actual verification that "core stays
provider-agnostic" (ADR-002/ADR-003) holds for a third provider, not just an
assertion in a docstring. Mirrors `tests/integrations/transformiq/
test_spreadsheet.py` and `test_exporter.py`'s own AWS-shaped fixtures.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO

from openpyxl import load_workbook

from crd.core.models.resource import Provenance, Resource
from crd.core.models.run import CollectorOutcome, RunResult
from crd.integrations.transformiq.exporter import TransformIQHttpExporter
from crd.integrations.transformiq.spreadsheet import build_workbook_bytes

_STARTED_AT = datetime(2026, 8, 26, 12, 0, 0, tzinfo=UTC)
_COMPLETED_AT = datetime(2026, 8, 26, 12, 5, 0, tzinfo=UTC)


def _ibm_resource(resource_id: str, **overrides: object) -> Resource:
    defaults: dict[str, object] = dict(
        provider="ibm",
        service="vpc",
        resource_type="instance",
        resource_id=resource_id,
        name=f"instance-{resource_id}",
        native_id=f"crn:v1:bluemix:public:is:us-south:a/account::instance:{resource_id}",
        region="us-south",
        account="00000000000000000000000000000000",
        tags={},
        metadata={"status": "running", "profile": "bx2-4x16"},
        provenance=Provenance(
            collected_at=_STARTED_AT, collector="ibm.vpc.instance", collector_version="0.1.0"
        ),
    )
    defaults.update(overrides)
    return Resource(**defaults)  # type: ignore[arg-type]


def _ibm_run_result() -> RunResult:
    resources = [
        _ibm_resource("0717_1234"),
        _ibm_resource(
            "guid-cos-1",
            service="cos",
            resource_type="instance",
            native_id="crn:v1:bluemix:public:cloud-object-storage:global:a/account:guid-cos-1::",
            region="global",
            metadata={"state": "active"},
        ),
        _ibm_resource(
            "AccessGroupId-1",
            service="iam",
            resource_type="access_group",
            native_id="https://iam.cloud.ibm.com/v2/groups/AccessGroupId-1",
            region=None,
            metadata={"description": "Developers"},
        ),
    ]
    outcomes = [
        CollectorOutcome(collector="ibm.vpc.instance", status="success", resource_count=1),
        CollectorOutcome(collector="ibm.cos.instance", status="success", resource_count=1),
        CollectorOutcome(collector="ibm.iam.access_group", status="success", resource_count=1),
    ]
    return RunResult(
        run_id="run-ibm-1",
        provider="ibm",
        started_at=_STARTED_AT,
        completed_at=_COMPLETED_AT,
        resources=resources,
        outcomes=outcomes,
    )


def test_ibm_run_result_flows_through_the_spreadsheet_builder_unchanged() -> None:
    result = _ibm_run_result()

    workbook = load_workbook(BytesIO(build_workbook_bytes(result)))

    assert workbook.sheetnames == ["Run", "Resources"]

    run_rows = list(workbook["Run"].iter_rows(values_only=True))
    run_fields = {field: value for field, value in run_rows[1:]}
    assert run_fields["provider"] == "ibm"
    assert run_fields["run_id"] == "run-ibm-1"
    assert json.loads(run_fields["regions"]) == ["global", "us-south"]
    assert json.loads(run_fields["collectors"]) == [
        "ibm.vpc.instance",
        "ibm.cos.instance",
        "ibm.iam.access_group",
    ]

    resource_rows = list(workbook["Resources"].iter_rows(values_only=True))
    header, data_rows = resource_rows[0], resource_rows[1:]
    rows = [dict(zip(header, row, strict=True)) for row in data_rows]
    assert len(rows) == 3
    assert {row["service"] for row in rows} == {"vpc", "cos", "iam"}
    assert {row["resource_type"] for row in rows} == {"instance", "access_group"}
    vpc_row = next(row for row in rows if row["service"] == "vpc")
    assert json.loads(vpc_row["metadata_json"]) == {"status": "running", "profile": "bx2-4x16"}


class _FakeTransformIQClient:
    """Records every call - mirrors `test_exporter.py::FakeClient`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def begin_run(self, payload: dict[str, object]) -> dict[str, object]:
        self.calls.append(("begin", payload))
        return {}

    def append_resources(
        self, run_id: str, resources: list[dict[str, object]]
    ) -> dict[str, object]:
        self.calls.append(("append", resources))
        return {"accepted": len(resources)}

    def finalize_run(self, run_id: str, payload: dict[str, object]) -> dict[str, object]:
        self.calls.append(("finalize", payload))
        return {}


def test_ibm_run_result_flows_through_the_transformiq_exporter_unchanged() -> None:
    client = _FakeTransformIQClient()
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]
    result = _ibm_run_result()

    exporter.export(result)

    assert [call[0] for call in client.calls] == ["begin", "append", "finalize"]

    begin_payload = client.calls[0][1]
    assert begin_payload["provider"] == "ibm"
    assert begin_payload["run_id"] == "run-ibm-1"
    assert begin_payload["regions"] == ["global", "us-south"]
    assert begin_payload["collectors"] == [
        "ibm.vpc.instance",
        "ibm.cos.instance",
        "ibm.iam.access_group",
    ]

    appended = client.calls[1][1]
    assert len(appended) == 3
    assert {resource["provider"] for resource in appended} == {"ibm"}

    finalize_payload = client.calls[2][1]
    assert len(finalize_payload["outcomes"]) == 3
