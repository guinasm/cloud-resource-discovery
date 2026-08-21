# Default XLSX snapshot export - see docs/ADR-007-spreadsheet-export-default.md.
# Gated by var.spreadsheet_export_enabled (default true, preserving the
# original always-on behavior) - the addendum in that ADR's Consequences
# section explains why a gate was added. Mirrors exactly how transformiq.tf
# gates its resources with var.transformiq_enabled: count = ... ? 1 : 0 on
# every resource here, and `[0]` on every reference to one of these
# resources from elsewhere (lambda.tf, outputs.tf).
#
# When enabled, this is also the discovery Lambda role's first write
# permission (s3:PutObject below) - distinct from ADR-005's events:PutRule,
# which lives on the separate control-plane role and remains that role's
# only write permission. See control_plane.tf's header comment.

resource "aws_s3_bucket" "spreadsheet_export" {
  count = var.spreadsheet_export_enabled ? 1 : 0
  bucket = coalesce(
    var.spreadsheet_export_bucket_name,
    "${var.project}-${var.environment}-discovery-exports-${data.aws_caller_identity.current.account_id}"
  )
}

resource "aws_s3_bucket_versioning" "spreadsheet_export" {
  count  = var.spreadsheet_export_enabled ? 1 : 0
  bucket = aws_s3_bucket.spreadsheet_export[0].id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "spreadsheet_export" {
  count  = var.spreadsheet_export_enabled ? 1 : 0
  bucket = aws_s3_bucket.spreadsheet_export[0].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "spreadsheet_export" {
  count  = var.spreadsheet_export_enabled ? 1 : 0
  bucket = aws_s3_bucket.spreadsheet_export[0].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "spreadsheet_export" {
  count  = var.spreadsheet_export_enabled && var.spreadsheet_export_retention_days > 0 ? 1 : 0
  bucket = aws_s3_bucket.spreadsheet_export[0].id

  rule {
    id     = "expire-run-snapshots"
    status = "Enabled"

    filter {
      prefix = "${var.spreadsheet_export_object_prefix}/"
    }

    expiration {
      days = var.spreadsheet_export_retention_days
    }
  }
}

resource "aws_iam_role_policy" "discovery_spreadsheet_export_write" {
  count = var.spreadsheet_export_enabled ? 1 : 0
  name  = "${var.project}-${var.environment}-discovery-spreadsheet-export-write"
  role  = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # The one write permission on the discovery Lambda's own role -
        # scoped to this bucket's export prefix only.
        Sid      = "SpreadsheetExportWrite"
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = "${aws_s3_bucket.spreadsheet_export[0].arn}/${var.spreadsheet_export_object_prefix}/*"
      }
    ]
  })
}
