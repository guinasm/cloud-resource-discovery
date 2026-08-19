# TransformIQ Cloud Collector export - see docs/ADR-004-transformiq-http-exporter.md.
# Off by default (var.transformiq_enabled = false) until a TransformIQ Cloud
# Collector connection exists to issue an API key against.
#
# The secret CONTAINER is created here so its ARN is deterministic and IAM
# can reference it directly. The secret VALUE is set out-of-band (AWS CLI or
# console) after TransformIQ issues the key - never through Terraform, per
# docs/CODING-STANDARDS.md ("no secrets in Terraform variables, state,
# source code, or CI logs"). Example, run once after `terraform apply`:
#
#   aws secretsmanager put-secret-value \
#     --secret-id "$(terraform output -raw transformiq_api_key_secret_arn)" \
#     --secret-string "<the key TransformIQ issued>"

resource "aws_secretsmanager_secret" "transformiq_api_key" {
  count       = var.transformiq_enabled ? 1 : 0
  name        = "${var.project}-${var.environment}-transformiq-api-key"
  description = "TransformIQ Cloud Collector API key for the discovery Lambda's export. Value set out-of-band, not by Terraform."
}

resource "aws_iam_role_policy" "transformiq_secret_read" {
  count = var.transformiq_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-discovery-transformiq-secret-read"
  role  = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "TransformIQApiKeyRead"
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.transformiq_api_key[0].arn
      }
    ]
  })
}
