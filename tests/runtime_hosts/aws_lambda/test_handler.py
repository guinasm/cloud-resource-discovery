from __future__ import annotations

import pytest
from pydantic import ValidationError
from pytest_mock import MockerFixture

from crd.core.exporters import InMemoryExporter
from crd.integrations.transformiq.exporter import TransformIQHttpExporter
from crd.providers.aws.spreadsheet_exporter import S3SpreadsheetExporter
from crd.runtime_hosts.aws_lambda import handler


@pytest.fixture(autouse=True)
def _spreadsheet_bucket_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """`_build_exporters()` fails loud at construction when
    `CRD_SPREADSHEET_BUCKET` is unset (docs/ADR-007-spreadsheet-export-default.md)
    - every test in this module except the one asserting that behavior needs
    it set."""
    monkeypatch.setenv("CRD_SPREADSHEET_BUCKET", "my-bucket")


def test_build_exporters_returns_in_memory_and_spreadsheet_when_transformiq_is_not_configured(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_URL", raising=False)
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", raising=False)
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")

    exporters = handler._build_exporters()

    assert len(exporters) == 2
    assert isinstance(exporters[0], InMemoryExporter)
    assert isinstance(exporters[1], S3SpreadsheetExporter)


def test_build_exporters_adds_transformiq_exporter_when_configured(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_URL", "https://transformiq.example")
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", "arn:aws:secretsmanager:x")
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.get_secret", return_value="the-api-key")

    exporters = handler._build_exporters()

    assert len(exporters) == 3
    assert isinstance(exporters[0], InMemoryExporter)
    assert isinstance(exporters[1], S3SpreadsheetExporter)
    assert isinstance(exporters[2], TransformIQHttpExporter)


def test_build_exporters_falls_back_to_in_memory_and_spreadsheet_when_the_secret_read_fails(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_URL", "https://transformiq.example")
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", "arn:aws:secretsmanager:x")
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")
    mocker.patch(
        "crd.runtime_hosts.aws_lambda.handler.get_secret", side_effect=RuntimeError("denied")
    )

    exporters = handler._build_exporters()

    assert len(exporters) == 2
    assert isinstance(exporters[0], InMemoryExporter)
    assert isinstance(exporters[1], S3SpreadsheetExporter)


def test_build_exporters_raises_when_spreadsheet_bucket_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CRD_SPREADSHEET_BUCKET", raising=False)

    with pytest.raises(ValidationError):
        handler._build_exporters()


def test_build_exporters_omits_spreadsheet_exporter_when_disabled(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.setenv("CRD_SPREADSHEET_ENABLED", "false")
    monkeypatch.delenv("CRD_SPREADSHEET_BUCKET", raising=False)
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_URL", raising=False)
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", raising=False)
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")

    exporters = handler._build_exporters()

    assert len(exporters) == 1
    assert isinstance(exporters[0], InMemoryExporter)
    assert not any(isinstance(exporter, S3SpreadsheetExporter) for exporter in exporters)


def test_build_exporters_returns_only_in_memory_when_spreadsheet_and_transformiq_are_both_disabled(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    # The new, previously impossible "neither configured" state - now
    # possible and valid, not silently allowed. Must not raise.
    monkeypatch.setenv("CRD_SPREADSHEET_ENABLED", "false")
    monkeypatch.delenv("CRD_SPREADSHEET_BUCKET", raising=False)
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_URL", raising=False)
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", raising=False)
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")

    exporters = handler._build_exporters()

    assert len(exporters) == 1
    assert isinstance(exporters[0], InMemoryExporter)
