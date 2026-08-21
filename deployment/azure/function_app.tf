# Discovery Function App, packaged from `build/package` - application
# source, host.json, the function_app.py entry shim, and vendored runtime
# dependencies. Run `./build.sh` before `terraform apply` (or after any
# dependency/source change) - see build.sh's header for why this isn't
# automatic, same reasoning as deployment/aws/build.sh.

data "archive_file" "discovery_source" {
  type        = "zip"
  source_dir  = "${path.module}/build/package"
  output_path = "${path.module}/build/discovery_source.zip"
}

resource "azurerm_resource_group" "crd" {
  name     = "${var.project}-${var.environment}-rg"
  location = var.location
}

# Required by the Azure Functions runtime for its own internal state
# (triggers, leases) - unrelated to any storage account CRD discovers.
resource "azurerm_storage_account" "function_runtime" {
  name                     = replace("${var.project}${var.environment}funcstate", "-", "")
  resource_group_name      = azurerm_resource_group.crd.name
  location                 = azurerm_resource_group.crd.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  min_tls_version          = "TLS1_2"
}

resource "azurerm_service_plan" "crd" {
  name                = "${var.project}-${var.environment}-plan"
  resource_group_name = azurerm_resource_group.crd.name
  location            = azurerm_resource_group.crd.location
  os_type             = "Linux"
  sku_name            = "Y1" # Consumption plan.
}

resource "azurerm_application_insights" "crd" {
  name                = "${var.project}-${var.environment}-insights"
  resource_group_name = azurerm_resource_group.crd.name
  location            = azurerm_resource_group.crd.location
  application_type    = "web"
  retention_in_days   = var.log_retention_days
}

resource "azurerm_linux_function_app" "discovery" {
  name                = "${var.project}-${var.environment}-discovery"
  resource_group_name = azurerm_resource_group.crd.name
  location            = azurerm_resource_group.crd.location
  service_plan_id     = azurerm_service_plan.crd.id

  storage_account_name       = azurerm_storage_account.function_runtime.name
  storage_account_access_key = azurerm_storage_account.function_runtime.primary_access_key

  # Dependencies are vendored by build.sh, not installed via Oryx remote
  # build - see build.sh's header. Unverified against a real deployment;
  # see TODO.md.
  zip_deploy_file = data.archive_file.discovery_source.output_path

  identity {
    type = "SystemAssigned"
  }

  site_config {
    application_insights_connection_string = azurerm_application_insights.crd.connection_string
    application_stack {
      python_version = "3.13"
    }
  }

  app_settings = {
    CRD_PROVIDER                                = "azure"
    CRD_ACCOUNT                                 = var.subscription_id
    CRD_SCHEDULE_CRON                           = var.schedule_cron
    "AzureWebJobs.scheduled_discovery.Disabled" = var.schedule_enabled ? "false" : "true"
    SCM_DO_BUILD_DURING_DEPLOYMENT              = "false"
    WEBSITE_RUN_FROM_PACKAGE                    = "1"
  }
}
