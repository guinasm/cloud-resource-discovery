output "lambda_function_name" {
  description = "Name of the discovery Lambda function."
  value       = aws_lambda_function.discovery.function_name
}

output "lambda_function_arn" {
  description = "ARN of the discovery Lambda function."
  value       = aws_lambda_function.discovery.arn
}

output "lambda_execution_role_arn" {
  description = "ARN of the Lambda execution role."
  value       = aws_iam_role.lambda_execution.arn
}

output "log_group_name" {
  description = "CloudWatch Logs group for the discovery Lambda."
  value       = aws_cloudwatch_log_group.discovery.name
}

output "discovery_config_parameter_name" {
  description = "SSM Parameter Store name holding the discovery run configuration."
  value       = aws_ssm_parameter.discovery_config.name
}

output "spreadsheet_export_bucket_name" {
  description = "S3 bucket name for the default XLSX run-snapshot export (see deployment/aws/spreadsheet_export.tf). Null when spreadsheet_export_enabled = false."
  value       = var.spreadsheet_export_enabled ? aws_s3_bucket.spreadsheet_export[0].bucket : null
}

output "spreadsheet_export_bucket_arn" {
  description = "ARN of the S3 bucket for the default XLSX run-snapshot export. Null when spreadsheet_export_enabled = false."
  value       = var.spreadsheet_export_enabled ? aws_s3_bucket.spreadsheet_export[0].arn : null
}

output "transformiq_api_key_secret_arn" {
  description = "ARN of the Secrets Manager secret to populate with the TransformIQ API key (see deployment/aws/transformiq.tf). Null when transformiq_enabled = false."
  value       = var.transformiq_enabled ? aws_secretsmanager_secret.transformiq_api_key[0].arn : null
}

output "control_plane_api_endpoint" {
  description = "Base URL of the control-plane API (see deployment/aws/control_plane.tf). Null when control_plane_enabled = false."
  value       = var.control_plane_enabled ? aws_apigatewayv2_stage.control[0].invoke_url : null
}

output "control_plane_auth_secret_arn" {
  description = "ARN of the Secrets Manager secret to populate with the control-plane's shared bearer token. Null when control_plane_enabled = false."
  value       = var.control_plane_enabled ? aws_secretsmanager_secret.control_plane_api_key[0].arn : null
}
