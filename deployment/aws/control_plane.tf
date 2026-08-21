# Control-plane API - see docs/ADR-005-control-plane-for-transformiq.md.
# Off by default (var.control_plane_enabled = false). Everything here is a
# separate Lambda, role, and API from the discovery stack: this function is
# the only one reachable from the public internet, so it deliberately gets
# none of the discovery Lambda's broad read-only AWS permissions - only
# what it needs to invoke that one function and manage one EventBridge
# rule. `events:PutRule` below is this control-plane role's only write
# permission - it is no longer the project's only write permission anywhere:
# the discovery Lambda's own role also gets one, scoped `s3:PutObject`, for
# the default spreadsheet export (spreadsheet_export.tf,
# docs/ADR-007-spreadsheet-export-default.md). Every other IAM statement in
# this deployment remains read-only.

resource "aws_secretsmanager_secret" "control_plane_api_key" {
  count       = var.control_plane_enabled ? 1 : 0
  name        = "${var.project}-${var.environment}-control-plane-api-key"
  description = "Shared bearer token external callers (e.g. TransformIQ) must present to the control-plane API. Value set out-of-band, not by Terraform."
}

resource "aws_cloudwatch_log_group" "control" {
  count             = var.control_plane_enabled ? 1 : 0
  name              = "/aws/lambda/${var.project}-${var.environment}-control"
  retention_in_days = var.log_retention_days
}

resource "aws_iam_role" "control_execution" {
  count = var.control_plane_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-control-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "lambda.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy" "control_logging" {
  count = var.control_plane_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-control-logging"
  role  = aws_iam_role.control_execution[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "${aws_cloudwatch_log_group.control[0].arn}:*"
      }
    ]
  })
}

resource "aws_iam_role_policy" "control_auth_secret_read" {
  count = var.control_plane_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-control-auth-secret-read"
  role  = aws_iam_role.control_execution[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ControlPlaneAuthSecretRead"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.control_plane_api_key[0].arn
      }
    ]
  })
}

resource "aws_iam_role_policy" "control_trigger_discovery" {
  count = var.control_plane_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-control-trigger-discovery"
  role  = aws_iam_role.control_execution[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # POST /runs - asynchronously invokes the discovery Lambda only;
        # never any other permission the discovery role itself holds.
        Sid      = "InvokeDiscoveryLambda"
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = aws_lambda_function.discovery.arn
      }
    ]
  })
}

resource "aws_iam_role_policy" "control_manage_schedule" {
  count = var.control_plane_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-control-manage-schedule"
  role  = aws_iam_role.control_execution[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # GET/PUT /schedule, scoped to the one scheduled-discovery rule.
        # events:PutRule is this control-plane role's only write permission
        # (the discovery role's own, separate write permission is
        # spreadsheet_export.tf's scoped s3:PutObject).
        Sid      = "ManageScheduledDiscoveryRule"
        Effect   = "Allow"
        Action   = ["events:DescribeRule", "events:PutRule"]
        Resource = aws_cloudwatch_event_rule.scheduled_discovery.arn
      }
    ]
  })
}

resource "aws_lambda_function" "control" {
  count         = var.control_plane_enabled ? 1 : 0
  function_name = "${var.project}-${var.environment}-control"
  role          = aws_iam_role.control_execution[0].arn
  handler       = "crd.runtime_hosts.aws_api.handler.lambda_handler"
  runtime       = "python3.13"

  # Shares the discovery Lambda's package - same source tree, only the
  # handler entrypoint differs, so no second build step exists.
  filename         = data.archive_file.discovery_source.output_path
  source_code_hash = data.archive_file.discovery_source.output_base64sha256

  timeout     = 10
  memory_size = 128
  layers      = var.lambda_layers

  environment {
    variables = {
      CRD_CONTROL_DISCOVERY_FUNCTION_NAME = aws_lambda_function.discovery.function_name
      CRD_CONTROL_SCHEDULE_RULE_NAME      = aws_cloudwatch_event_rule.scheduled_discovery.name
      CRD_CONTROL_AUTH_SECRET_ID          = aws_secretsmanager_secret.control_plane_api_key[0].arn
      POWERTOOLS_SERVICE_NAME             = "${var.project}-control"
      POWERTOOLS_METRICS_NAMESPACE        = var.project
    }
  }

  depends_on = [aws_cloudwatch_log_group.control]
}

resource "aws_apigatewayv2_api" "control" {
  count         = var.control_plane_enabled ? 1 : 0
  name          = "${var.project}-${var.environment}-control"
  protocol_type = "HTTP"
  description   = "Control plane: trigger an on-demand discovery run, read/update the scheduled-discovery cadence."
}

resource "aws_apigatewayv2_stage" "control" {
  count       = var.control_plane_enabled ? 1 : 0
  api_id      = aws_apigatewayv2_api.control[0].id
  name        = "$default"
  auto_deploy = true
}

resource "aws_apigatewayv2_integration" "control" {
  count                  = var.control_plane_enabled ? 1 : 0
  api_id                 = aws_apigatewayv2_api.control[0].id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.control[0].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "trigger_run" {
  count     = var.control_plane_enabled ? 1 : 0
  api_id    = aws_apigatewayv2_api.control[0].id
  route_key = "POST /runs"
  target    = "integrations/${aws_apigatewayv2_integration.control[0].id}"
}

resource "aws_apigatewayv2_route" "get_schedule" {
  count     = var.control_plane_enabled ? 1 : 0
  api_id    = aws_apigatewayv2_api.control[0].id
  route_key = "GET /schedule"
  target    = "integrations/${aws_apigatewayv2_integration.control[0].id}"
}

resource "aws_apigatewayv2_route" "update_schedule" {
  count     = var.control_plane_enabled ? 1 : 0
  api_id    = aws_apigatewayv2_api.control[0].id
  route_key = "PUT /schedule"
  target    = "integrations/${aws_apigatewayv2_integration.control[0].id}"
}

resource "aws_lambda_permission" "allow_apigateway" {
  count         = var.control_plane_enabled ? 1 : 0
  statement_id  = "AllowExecutionFromApiGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.control[0].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.control[0].execution_arn}/*/*"
}
