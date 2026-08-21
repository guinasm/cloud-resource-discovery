from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO

from openpyxl import load_workbook

from crd.core.models.resource import Cost, Relationship
from crd.core.models.run import CollectorOutcome, RunResult
from crd.integrations.transformiq.spreadsheet import build_workbook_bytes
from tests.conftest import make_resource

_STARTED_AT = datetime(2026, 8, 21, 2, 0, 0, tzinfo=UTC)
_COMPLETED_AT = datetime(2026, 8, 21, 2, 5, 0, tzinfo=UTC)

_RESOURCES_HEADER = (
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
)


def _result(
    resources: list | None = None, outcomes: list | None = None, run_id: str = "run-1"
) -> RunResult:
    return RunResult(
        run_id=run_id,
        provider="aws",
        started_at=_STARTED_AT,
        completed_at=_COMPLETED_AT,
        resources=resources or [],
        outcomes=outcomes or [],
    )


def _load(result: RunResult):
    return load_workbook(BytesIO(build_workbook_bytes(result)))


def _run_fields(workbook) -> dict[str, object]:
    rows = list(workbook["Run"].iter_rows(values_only=True))
    assert rows[0] == ("field", "value")
    return {field: value for field, value in rows[1:]}


def _resources_rows(workbook) -> list[dict[str, object]]:
    rows = list(workbook["Resources"].iter_rows(values_only=True))
    header, data_rows = rows[0], rows[1:]
    assert header == _RESOURCES_HEADER
    return [dict(zip(header, row, strict=True)) for row in data_rows]


def test_workbook_has_exactly_the_run_and_resources_sheets_in_order() -> None:
    workbook = _load(_result())

    assert workbook.sheetnames == ["Run", "Resources"]


def test_run_sheet_has_the_nine_contract_fields_in_order() -> None:
    workbook = _load(_result())

    field_names = list(_run_fields(workbook).keys())

    assert field_names == [
        "schema_version",
        "run_id",
        "provider",
        "account",
        "regions",
        "collectors",
        "started_at",
        "completed_at",
        "outcomes",
    ]


def test_run_sheet_values_reflect_the_run_result() -> None:
    resources = [
        make_resource("r-1", region="us-east-1", account="123456789012"),
        make_resource("r-2", region="sa-east-1", account="123456789012"),
    ]
    outcomes = [
        CollectorOutcome(collector="aws.ec2.instance", status="success", resource_count=2),
        CollectorOutcome(collector="aws.s3.bucket", status="error", resource_count=0, error="boom"),
    ]
    workbook = _load(_result(resources, outcomes))

    fields = _run_fields(workbook)

    assert fields["schema_version"] == "1.0"
    assert fields["run_id"] == "run-1"
    assert fields["provider"] == "aws"
    assert fields["account"] == "123456789012"
    assert json.loads(fields["regions"]) == ["sa-east-1", "us-east-1"]
    assert json.loads(fields["collectors"]) == ["aws.ec2.instance", "aws.s3.bucket"]
    assert fields["started_at"] == "2026-08-21T02:00:00Z"
    assert fields["completed_at"] == "2026-08-21T02:05:00Z"
    assert json.loads(fields["outcomes"]) == [
        {
            "collector": "aws.ec2.instance",
            "status": "success",
            "resource_count": 2,
            "error": None,
            "duration_ms": None,
        },
        {
            "collector": "aws.s3.bucket",
            "status": "error",
            "resource_count": 0,
            "error": "boom",
            "duration_ms": None,
        },
    ]


def test_resources_sheet_header_matches_the_contract_exactly_with_no_provider_column() -> None:
    workbook = _load(_result([make_resource("r-1")]))

    header = list(workbook["Resources"].iter_rows(values_only=True))[0]

    assert header == _RESOURCES_HEADER
    assert "provider" not in header


def test_resources_sheet_flattens_tags_metadata_relationships_as_single_json_columns() -> None:
    resource = make_resource(
        "r-1",
        tags={"Environment": "prod"},
        metadata={"instance_type": "t3.micro"},
        relationships=[Relationship(type="member_of", target_resource_id="vpc-1")],
    )
    workbook = _load(_result([resource]))

    row = _resources_rows(workbook)[0]

    assert json.loads(row["tags_json"]) == {"Environment": "prod"}
    assert json.loads(row["metadata_json"]) == {"instance_type": "t3.micro"}
    assert json.loads(row["relationships_json"]) == [
        {
            "type": "member_of",
            "target_resource_id": "vpc-1",
            "target_native_id": None,
            "metadata": {},
        }
    ]


def test_cost_json_round_trips_as_a_single_json_column_when_present() -> None:
    resource = make_resource(
        "r-1",
        cost=Cost(amount=12.5, currency="USD", period="monthly", source="test", confidence="high"),
    )
    workbook = _load(_result([resource]))

    row = _resources_rows(workbook)[0]

    assert json.loads(row["cost_json"]) == {
        "amount": 12.5,
        "currency": "USD",
        "period": "monthly",
        "source": "test",
        "confidence": "high",
        "metadata": {},
    }


def test_cost_json_is_blank_not_the_string_null_when_cost_is_absent() -> None:
    workbook = _load(_result([make_resource("r-1")]))

    row = _resources_rows(workbook)[0]

    assert row["cost_json"] is None


def test_provenance_json_round_trips_as_a_single_json_column() -> None:
    workbook = _load(_result([make_resource("r-1")]))

    row = _resources_rows(workbook)[0]

    provenance = json.loads(row["provenance_json"])
    assert provenance["collector"] == "fake"
    assert provenance["collector_version"] == "0.1.0"


def test_resource_with_a_blank_resource_id_is_still_written_not_filtered() -> None:
    resource = make_resource(resource_id="")
    workbook = _load(_result([resource]))

    rows = _resources_rows(workbook)

    assert len(rows) == 1
    assert rows[0]["service"] == "ec2"


def test_empty_run_result_still_produces_a_valid_openable_workbook() -> None:
    workbook = _load(_result())

    fields = _run_fields(workbook)
    assert fields["account"] is None
    assert json.loads(fields["regions"]) == []
    assert json.loads(fields["collectors"]) == []
    assert json.loads(fields["outcomes"]) == []
    assert _resources_rows(workbook) == []
