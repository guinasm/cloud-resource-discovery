from __future__ import annotations

import pytest
from pytest_mock import MockerFixture

from crd.core.exporters import InMemoryExporter
from crd.integrations.transformiq.exporter import TransformIQHttpExporter
from crd.runtime_hosts.aws_lambda import handler


def test_build_exporters_returns_only_in_memory_when_transformiq_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_URL", raising=False)
    monkeypatch.delenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", raising=False)

    exporters = handler._build_exporters()

    assert len(exporters) == 1
    assert isinstance(exporters[0], InMemoryExporter)


def test_build_exporters_adds_transformiq_exporter_when_configured(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_URL", "https://transformiq.example")
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", "arn:aws:secretsmanager:x")
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.get_secret", return_value="the-api-key")

    exporters = handler._build_exporters()

    assert len(exporters) == 2
    assert isinstance(exporters[0], InMemoryExporter)
    assert isinstance(exporters[1], TransformIQHttpExporter)


def test_build_exporters_falls_back_to_in_memory_when_the_secret_read_fails(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_URL", "https://transformiq.example")
    monkeypatch.setenv("CRD_TRANSFORMIQ_API_KEY_SECRET_ID", "arn:aws:secretsmanager:x")
    mocker.patch("crd.runtime_hosts.aws_lambda.handler.build_session")
    mocker.patch(
        "crd.runtime_hosts.aws_lambda.handler.get_secret", side_effect=RuntimeError("denied")
    )

    exporters = handler._build_exporters()

    assert len(exporters) == 1
    assert isinstance(exporters[0], InMemoryExporter)
