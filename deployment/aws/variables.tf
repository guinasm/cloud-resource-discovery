variable "project" {
  description = "Project name used as a resource name prefix."
  type        = string
  default     = "crd"
}

variable "environment" {
  description = "Deployment environment identifier, e.g. dev, staging, prod."
  type        = string
  default     = "dev"
}

variable "region" {
  description = "AWS region to deploy into."
  type        = string
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for the discovery Lambda."
  type        = number
  default     = 30
}

variable "lambda_timeout_seconds" {
  description = "Discovery Lambda timeout."
  type        = number
  default     = 300
}

variable "lambda_memory_mb" {
  description = "Discovery Lambda memory allocation."
  type        = number
  default     = 512
}

variable "lambda_layers" {
  description = <<-EOT
    Optional list of Lambda Layer ARNs to attach (e.g. a Powertools/Pydantic
    dependency layer). Left empty by default; see TODO.md for the packaging
    decision this is standing in for.
  EOT
  type        = list(string)
  default     = []
}

variable "schedule_expression" {
  description = "EventBridge schedule expression for scheduled discovery runs."
  type        = string
  default     = "rate(1 day)"
}

variable "schedule_enabled" {
  description = "Whether the scheduled discovery rule is enabled. Off by default until collectors exist."
  type        = bool
  default     = false
}

variable "discovery_config" {
  description = "Non-secret discovery run configuration, stored in SSM Parameter Store as JSON."
  type = object({
    provider   = optional(string, "aws")
    collectors = optional(list(string), [])
  })
  default = {}
}

variable "transformiq_enabled" {
  description = <<-EOT
    Whether to provision the TransformIQ Cloud Collector export: the
    Secrets Manager secret container, its IAM read grant, and the discovery
    Lambda's CRD_TRANSFORMIQ_* env vars. Off by default until a TransformIQ
    Cloud Collector connection exists to issue an API key against - see
    docs/ADR-004-transformiq-http-exporter.md.
  EOT
  type        = bool
  default     = false
}

variable "transformiq_api_url" {
  description = "Base URL of the TransformIQ Cloud Collector API. Required when transformiq_enabled = true; not itself a secret."
  type        = string
  default     = ""
}

variable "spreadsheet_export_enabled" {
  description = <<-EOT
    Whether to provision the default XLSX run-snapshot export: the S3
    bucket, its IAM write grant, and the discovery Lambda's
    CRD_SPREADSHEET_BUCKET/CRD_SPREADSHEET_PREFIX env vars (see
    docs/ADR-007-spreadsheet-export-default.md). Default `true` preserves
    today's always-on behavior; set `false` for a client that only wants
    the TransformIQ API export (`var.transformiq_enabled`), or that can't
    take a new S3 write permission at all. Mirrors how `transformiq_enabled`
    already gates the API side - same convention, applied to the other
    output mechanism.
  EOT
  type        = bool
  default     = true
}

variable "spreadsheet_export_bucket_name" {
  description = <<-EOT
    S3 bucket name for the default XLSX run-snapshot export (see
    docs/ADR-007-spreadsheet-export-default.md). Default `null` auto-names it
    "$${project}-$${environment}-discovery-exports-$${account_id}" - the
    account ID is folded in because S3 bucket names are globally unique and
    multiple independent client deployments will likely share the same
    project/environment defaults otherwise.
  EOT
  type        = string
  default     = null
}

variable "spreadsheet_export_object_prefix" {
  description = <<-EOT
    Object key prefix for run-snapshot exports, e.g.
    "<prefix>/2026/08/21/<run_id>.xlsx". Feeds both the Lambda's
    CRD_SPREADSHEET_PREFIX env var and the IAM policy's Resource glob so the
    two cannot drift apart.
  EOT
  type        = string
  default     = "discovery-runs"
}

variable "spreadsheet_export_retention_days" {
  description = <<-EOT
    Lifecycle expiration for objects under spreadsheet_export_object_prefix,
    in days. `0` disables the lifecycle rule (keep every snapshot
    indefinitely). Default of 90 is a judgment call, not a validated
    requirement - see TODO.md.
  EOT
  type        = number
  default     = 90
}

variable "control_plane_enabled" {
  description = <<-EOT
    Whether to provision the control-plane API (API Gateway HTTP API + a
    separate, minimally-privileged Lambda) that lets an external caller
    such as TransformIQ trigger an on-demand run and read/update the
    scheduled-discovery cadence at runtime. Off by default - see
    docs/ADR-005-control-plane-for-transformiq.md.
  EOT
  type        = bool
  default     = false
}
