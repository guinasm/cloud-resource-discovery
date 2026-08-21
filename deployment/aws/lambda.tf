# Discovery Lambda, packaged from `build/package` - application source plus
# vendored runtime dependencies. Run `./build.sh` before `terraform apply`
# (or after any dependency/source change); `var.lambda_layers` remains
# available if you'd rather attach a shared dependency layer instead - see
# TODO.md for that tradeoff.

data "archive_file" "discovery_source" {
  type        = "zip"
  source_dir  = "${path.module}/build/package"
  output_path = "${path.module}/build/discovery_source.zip"
}

data "aws_caller_identity" "current" {}

resource "aws_cloudwatch_log_group" "discovery" {
  name              = "/aws/lambda/${var.project}-${var.environment}-discovery"
  retention_in_days = var.log_retention_days
}

resource "aws_ssm_parameter" "discovery_config" {
  name = "/${var.project}/${var.environment}/discovery/config"
  type = "String"
  value = jsonencode({
    provider   = var.discovery_config.provider
    collectors = var.discovery_config.collectors
  })
}

resource "aws_lambda_function" "discovery" {
  function_name = "${var.project}-${var.environment}-discovery"
  role          = aws_iam_role.lambda_execution.arn
  handler       = "crd.runtime_hosts.aws_lambda.handler.lambda_handler"
  runtime       = "python3.13"

  filename         = data.archive_file.discovery_source.output_path
  source_code_hash = data.archive_file.discovery_source.output_base64sha256

  timeout     = var.lambda_timeout_seconds
  memory_size = var.lambda_memory_mb
  layers      = var.lambda_layers

  environment {
    variables = merge(
      {
        CRD_PROVIDER                 = "aws"
        CRD_REGION                   = var.region
        CRD_ACCOUNT                  = data.aws_caller_identity.current.account_id
        CRD_LOG_LEVEL                = "INFO"
        POWERTOOLS_SERVICE_NAME      = "${var.project}-discovery"
        POWERTOOLS_METRICS_NAMESPACE = var.project
        # Explicit signal to the Python side, unconditional even when the
        # export itself is disabled - see docs/ADR-007-spreadsheet-export-default.md
        # addendum. The bucket/prefix env vars below are conditional, unlike
        # this one.
        CRD_SPREADSHEET_ENABLED = var.spreadsheet_export_enabled
      },
      # Default XLSX snapshot export env vars, only when enabled - see
      # spreadsheet_export.tf.
      var.spreadsheet_export_enabled ? {
        CRD_SPREADSHEET_BUCKET = aws_s3_bucket.spreadsheet_export[0].bucket
        CRD_SPREADSHEET_PREFIX = var.spreadsheet_export_object_prefix
      } : {},
      # TransformIQ export env vars, only when enabled - see transformiq.tf.
      var.transformiq_enabled ? {
        CRD_TRANSFORMIQ_API_URL           = var.transformiq_api_url
        CRD_TRANSFORMIQ_API_KEY_SECRET_ID = aws_secretsmanager_secret.transformiq_api_key[0].arn
      } : {}
    )
  }

  depends_on = [aws_cloudwatch_log_group.discovery]
}
