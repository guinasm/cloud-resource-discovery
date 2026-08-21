"""`S3SpreadsheetExporter`: writes the default, always-on XLSX snapshot of
every completed `RunResult` to the client's own S3 bucket - see
`docs/ADR-007-spreadsheet-export-default.md`.

Unlike `TransformIQHttpExporter` (optional, off until a TransformIQ
connection exists), this is CRD's *default* durable output: with no other
exporter configured, a client would otherwise get nothing durable at all
from a passively-deployed Lambda. `S3SpreadsheetSettings` reflects that by
requiring `CRD_SPREADSHEET_BUCKET` - constructing it with that unset raises
immediately at composition-root time (Lambda cold start), rather than
silently degrading, the way `TransformIQSettings.enabled` does for its
genuinely optional integration. Once constructed, `export()` still never
fails the discovery run on a write error - the loud failure is config-time
only, mirroring the isolation contract every other `Exporter` in this
codebase follows.

The workbook itself is built by `integrations/transformiq/spreadsheet.py`
(`build_workbook_bytes`) - this module's only job is "upload the bytes",
so the future Azure `BlobSpreadsheetExporter` can reuse that builder
unchanged.
"""

from __future__ import annotations

import boto3
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools.metrics import MetricUnit
from pydantic_settings import BaseSettings, SettingsConfigDict

from crd.core.models.run import RunResult
from crd.integrations.transformiq.spreadsheet import build_workbook_bytes

logger = Logger()
metrics = Metrics()

_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_LATEST_OBJECT_NAME = "latest.xlsx"


class S3SpreadsheetSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRD_SPREADSHEET_")

    bucket: str
    """S3 bucket the workbook snapshot is written to. Required - see this
    module's docstring for why this exporter fails loud at construction
    time rather than degrading like `TransformIQSettings`."""

    prefix: str = "discovery-runs"
    """Object key prefix, shared with `deployment/aws/spreadsheet_export.tf`'s
    IAM `Resource` glob so the two can't drift apart."""

    write_latest: bool = True
    """Also write `{prefix}/latest.xlsx` alongside the run-scoped object, so
    a client can always fetch the most recent snapshot without knowing a
    `run_id`."""


class S3SpreadsheetExporter:
    """Uploads the XLSX workbook for a completed `RunResult` to S3."""

    name = "aws.s3_spreadsheet"

    def __init__(
        self, settings: S3SpreadsheetSettings, *, session: boto3.Session | None = None
    ) -> None:
        self._settings = settings
        self._session = session

    def export(self, result: RunResult) -> None:
        try:
            self._export(result)
        except Exception as exc:  # noqa: BLE001 - isolate: never fail the discovery run
            logger.warning("spreadsheet export failed", run_id=result.run_id, error=str(exc))
            metrics.add_metric(name="SpreadsheetExportErrors", unit=MetricUnit.Count, value=1)

    def _export(self, result: RunResult) -> None:
        # Lazy client construction, same pattern as
        # `providers/aws/secrets.py::get_secret`.
        client = (self._session or boto3.Session()).client("s3")
        body = build_workbook_bytes(result)

        run_key = f"{self._settings.prefix}/{result.started_at:%Y/%m/%d}/{result.run_id}.xlsx"
        client.put_object(
            Bucket=self._settings.bucket, Key=run_key, Body=body, ContentType=_CONTENT_TYPE
        )
        written = [run_key]

        if self._settings.write_latest:
            latest_key = f"{self._settings.prefix}/{_LATEST_OBJECT_NAME}"
            client.put_object(
                Bucket=self._settings.bucket, Key=latest_key, Body=body, ContentType=_CONTENT_TYPE
            )
            written.append(latest_key)

        metrics.add_metric(name="SpreadsheetExportWritten", unit=MetricUnit.Count, value=1)
        logger.info(
            "spreadsheet export completed",
            run_id=result.run_id,
            bucket=self._settings.bucket,
            keys=written,
        )
