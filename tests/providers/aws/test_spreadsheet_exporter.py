from __future__ import annotations

from datetime import UTC, datetime

import boto3
import pytest
from pydantic import ValidationError
from pytest_mock import MockerFixture

from crd.core.models.run import RunResult
from crd.providers.aws.spreadsheet_exporter import S3SpreadsheetExporter, S3SpreadsheetSettings

_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _result() -> RunResult:
    now = datetime(2026, 8, 21, 2, 0, 0, tzinfo=UTC)
    return RunResult(run_id="run-1", provider="aws", started_at=now, completed_at=now)


def test_settings_raises_when_bucket_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CRD_SPREADSHEET_BUCKET", raising=False)

    with pytest.raises(ValidationError):
        S3SpreadsheetSettings()


def test_settings_reads_bucket_and_defaults_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRD_SPREADSHEET_BUCKET", "my-bucket")
    monkeypatch.delenv("CRD_SPREADSHEET_PREFIX", raising=False)

    settings = S3SpreadsheetSettings()

    assert settings.enabled is True
    assert settings.bucket == "my-bucket"
    assert settings.prefix == "discovery-runs"
    assert settings.write_latest is True


def test_settings_disabled_does_not_require_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRD_SPREADSHEET_ENABLED", "false")
    monkeypatch.delenv("CRD_SPREADSHEET_BUCKET", raising=False)

    settings = S3SpreadsheetSettings()  # must not raise

    assert settings.enabled is False
    assert settings.bucket is None


def test_settings_enabled_default_still_raises_when_bucket_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Locks in the preserved fail-loud guarantee: `enabled` defaults `True`,
    # matching today's behavior, so an unset bucket still raises.
    monkeypatch.delenv("CRD_SPREADSHEET_ENABLED", raising=False)
    monkeypatch.delenv("CRD_SPREADSHEET_BUCKET", raising=False)

    with pytest.raises(ValidationError):
        S3SpreadsheetSettings()


def test_export_writes_the_run_object_and_the_latest_object(mocker: MockerFixture) -> None:
    session = boto3.Session(region_name="us-east-1")
    client = mocker.patch.object(session, "client").return_value
    settings = S3SpreadsheetSettings(bucket="my-bucket", prefix="discovery-runs")
    exporter = S3SpreadsheetExporter(settings, session=session)

    exporter.export(_result())

    session.client.assert_called_once_with("s3")
    assert client.put_object.call_count == 2
    run_call, latest_call = client.put_object.call_args_list

    assert run_call.kwargs["Bucket"] == "my-bucket"
    assert run_call.kwargs["Key"] == "discovery-runs/2026/08/21/run-1.xlsx"
    assert run_call.kwargs["ContentType"] == _CONTENT_TYPE
    assert isinstance(run_call.kwargs["Body"], bytes)

    assert latest_call.kwargs["Bucket"] == "my-bucket"
    assert latest_call.kwargs["Key"] == "discovery-runs/latest.xlsx"
    assert latest_call.kwargs["ContentType"] == _CONTENT_TYPE


def test_export_writes_only_the_run_object_when_write_latest_is_false(
    mocker: MockerFixture,
) -> None:
    session = boto3.Session(region_name="us-east-1")
    client = mocker.patch.object(session, "client").return_value
    settings = S3SpreadsheetSettings(bucket="my-bucket", write_latest=False)
    exporter = S3SpreadsheetExporter(settings, session=session)

    exporter.export(_result())

    assert client.put_object.call_count == 1


def test_export_never_raises_when_put_object_fails(mocker: MockerFixture) -> None:
    session = boto3.Session(region_name="us-east-1")
    client = mocker.patch.object(session, "client").return_value
    client.put_object.side_effect = RuntimeError("access denied")
    settings = S3SpreadsheetSettings(bucket="my-bucket")
    exporter = S3SpreadsheetExporter(settings, session=session)

    exporter.export(_result())  # must not raise


def test_export_builds_its_own_session_when_none_is_given(mocker: MockerFixture) -> None:
    fake_session = boto3.Session(region_name="us-east-1")
    client = mocker.patch.object(fake_session, "client").return_value
    mocker.patch("crd.providers.aws.spreadsheet_exporter.boto3.Session", return_value=fake_session)
    settings = S3SpreadsheetSettings(bucket="my-bucket")
    exporter = S3SpreadsheetExporter(settings)

    exporter.export(_result())

    assert client.put_object.call_count == 2
