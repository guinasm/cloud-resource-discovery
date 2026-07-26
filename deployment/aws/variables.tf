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
