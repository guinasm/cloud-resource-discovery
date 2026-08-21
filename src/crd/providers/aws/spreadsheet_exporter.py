"""`S3SpreadsheetExporter`: writes the default XLSX snapshot of every
completed `RunResult` to the client's own S3 bucket - see
`docs/ADR-007-spreadsheet-export-default.md` and its Consequences addendum.

Enabled by default (`S3SpreadsheetSettings.enabled`, default `True`) since
this remains CRD's default durable output: with no exporter configured, a
client would otherwise get nothing durable at all from a passively-deployed
Lambda. Unlike `TransformIQSettings.enabled`, which degrades gracefully
when its optional integration is unconfigured, `S3SpreadsheetSettings`
still fails loud when `enabled=True` (the common/default case) and
`bucket` is unset - constructing it that way raises immediately at
composition-root time (Lambda cold start), preserving ADR-007's original
guarantee exactly. Setting `enabled=False` is a deliberate, deploy-time
opt-out (`deployment/aws/spreadsheet_export.tf`'s
`var.spreadsheet_export_enabled`) for a client that only wants the
TransformIQ API export, or that can't take a new S3 write permission at
all - in that case `bucket` is not required. Once constructed with
`enabled=True`, `export()` still never fails the discovery run on a write
error - the loud failure is config-time only, mirroring the isolation
contract every other `Exporter` in this codebase follows.

The workbook itself is built by `integrations/transformiq/spreadsheet.py`
(`build_workbook_bytes`) - this module's only job is "upload the bytes",
so the future Azure `BlobSpreadsheetExporter` can reuse that builder
unchanged.
"""

from __future__ import annotations

import boto3
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools.metrics import MetricUnit
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from crd.core.models.run import RunResult
from crd.integrations.transformiq.spreadsheet import build_workbook_bytes

logger = Logger()
metrics = Metrics()

_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_LATEST_OBJECT_NAME = "latest.xlsx"


class S3SpreadsheetSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRD_SPREADSHEET_")

    enabled: bool = True
    """Whether the spreadsheet export is provisioned at all
    (`deployment/aws/spreadsheet_export.tf`'s `var.spreadsheet_export_enabled`,
    default `True` - preserves CRD's original always-on behavior). `False`
    is a deliberate per-client opt-out; see this module's docstring."""

    bucket: str | None = None
    """S3 bucket the workbook snapshot is written to. Required when
    `enabled=True` (see the `model_validator` below) - see this module's
    docstring for why this exporter fails loud at construction time in
    that case rather than degrading like `TransformIQSettings`. Not
    required when `enabled=False`."""

    prefix: str = "discovery-runs"
    """Object key prefix, shared with `deployment/aws/spreadsheet_export.tf`'s
    IAM `Resource` glob so the two can't drift apart."""

    write_latest: bool = True
    """Also write `{prefix}/latest.xlsx` alongside the run-scoped object, so
    a client can always fetch the most recent snapshot without knowing a
    `run_id`."""

    @model_validator(mode="after")
    def _require_bucket_when_enabled(self) -> S3SpreadsheetSettings:
        # Preserves ADR-007's fail-loud guarantee for the common/default
        # case (enabled=True): a missing bucket is a misconfiguration, not
        # a silent no-op. enabled=False skips the requirement entirely -
        # that's a clean, deliberate opt-out, not a misconfiguration.
        if self.enabled and self.bucket is None:
            raise ValueError(
                "CRD_SPREADSHEET_BUCKET is required when CRD_SPREADSHEET_ENABLED is true "
                "(the default) - set a bucket, or set CRD_SPREADSHEET_ENABLED=false to opt "
                "out of the spreadsheet export entirely."
            )
        return self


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
        # `bucket` is only `None` when `enabled=False` (see
        # `S3SpreadsheetSettings`'s validator), and `_build_exporters()`
        # never constructs this exporter in that case - so this always
        # holds in practice. The assert narrows the type for mypy and turns
        # a violated invariant into a caught, isolated failure (see
        # `export()`) rather than a `put_object` call with `Bucket=None`.
        assert self._settings.bucket is not None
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
