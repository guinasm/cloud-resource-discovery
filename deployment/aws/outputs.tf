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
