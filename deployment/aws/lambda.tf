# Discovery Lambda: packaged from the application source only. Runtime
# dependencies (pydantic, aws-lambda-powertools) are not vendored here - see
# `lambda_layers` in variables.tf and TODO.md for the packaging decision.

data "archive_file" "discovery_source" {
  type        = "zip"
  source_dir  = "${path.module}/../../src"
  output_path = "${path.module}/build/discovery_source.zip"
}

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
    variables = {
      CRD_PROVIDER              = "aws"
      CRD_REGION                = var.region
      CRD_LOG_LEVEL              = "INFO"
      POWERTOOLS_SERVICE_NAME    = "${var.project}-discovery"
      POWERTOOLS_METRICS_NAMESPACE = var.project
    }
  }

  depends_on = [aws_cloudwatch_log_group.discovery]
}
