variable "subscription_id" {
  description = "Azure subscription to deploy into and discover."
  type        = string
}

variable "location" {
  description = "Azure region to deploy the Function App and its supporting resources into."
  type        = string
}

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

variable "log_retention_days" {
  description = "Application Insights / Log Analytics retention for the discovery Function App."
  type        = number
  default     = 30
}

variable "schedule_cron" {
  description = "NCRONTAB expression for scheduled discovery runs (6 fields: second minute hour day month day-of-week)."
  type        = string
  default     = "0 0 0 * * *"
}

variable "schedule_enabled" {
  description = "Whether the scheduled discovery timer trigger is enabled. Off by default, mirroring deployment/aws's schedule_enabled."
  type        = bool
  default     = false
}
