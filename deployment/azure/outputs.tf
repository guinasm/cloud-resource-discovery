output "function_app_name" {
  description = "Name of the discovery Function App."
  value       = azurerm_linux_function_app.discovery.name
}

output "function_app_default_hostname" {
  description = "Default hostname of the discovery Function App (the on-demand trigger is at https://<this>/api/runs)."
  value       = azurerm_linux_function_app.discovery.default_hostname
}

output "function_app_identity_principal_id" {
  description = "Principal ID of the Function App's system-assigned Managed Identity."
  value       = azurerm_linux_function_app.discovery.identity[0].principal_id
}

output "resource_group_name" {
  description = "Resource group holding every resource this deployment created."
  value       = azurerm_resource_group.crd.name
}

output "application_insights_name" {
  description = "Application Insights resource collecting the Function App's logs."
  value       = azurerm_application_insights.crd.name
}
