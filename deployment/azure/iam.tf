# Least-privilege RBAC: one custom role holding only the `*/read` actions
# each registered collector needs, assigned to the Function App's
# system-assigned Managed Identity at subscription scope. Every action
# below is read-only and commented with the collector that needs it,
# mirroring deployment/aws/iam.tf's per-statement documentation
# (docs/CONTRIBUTING.md "Add only required IAM actions and document them").
#
# Azure RBAC actions are coarser-grained than AWS IAM (no equivalent to
# scoping a single action to one resource ARN the way
# `lambda:InvokeFunction` was scoped to one function in ADR-005's control
# plane) - `assignable_scopes`/the role assignment below are still scoped
# to this one subscription, not "*", which is the finest grain ARM offers
# for a read-everything role.

resource "azurerm_role_definition" "discovery_read" {
  name        = "${var.project}-${var.environment}-discovery-read"
  scope       = "/subscriptions/${var.subscription_id}"
  description = "Read-only access for CRD's Azure discovery collectors and cost enricher. No write or delete action is granted."

  permissions {
    actions = [
      "Microsoft.Compute/virtualMachines/read",       # azure.compute.virtual_machine
      "Microsoft.Network/virtualNetworks/read",       # azure.network.virtual_network, azure.network.subnet
      "Microsoft.Network/networkSecurityGroups/read", # azure.network.security_group
      "Microsoft.Network/loadBalancers/read",         # azure.network.load_balancer
      "Microsoft.Storage/storageAccounts/read",       # azure.storage.storage_account
      "Microsoft.Authorization/roleDefinitions/read", # azure.authorization.role_definition
      "Microsoft.Authorization/roleAssignments/read", # azure.authorization.role_assignment
      "Microsoft.Web/sites/read",                     # azure.web.function_app
      "Microsoft.Sql/servers/read",                   # azure.sql.database
      "Microsoft.Sql/servers/databases/read",         # azure.sql.database
      "Microsoft.DocumentDB/databaseAccounts/read",   # azure.cosmosdb.database_account
      "Microsoft.ServiceBus/namespaces/read",         # azure.servicebus.queue, azure.servicebus.topic
      "Microsoft.ServiceBus/namespaces/queues/read",  # azure.servicebus.queue
      "Microsoft.ServiceBus/namespaces/topics/read",  # azure.servicebus.topic
      "Microsoft.CostManagement/query/action",        # azure.cost enricher (actual spend)
    ]
    not_actions = []
  }

  assignable_scopes = ["/subscriptions/${var.subscription_id}"]
}

resource "azurerm_role_assignment" "discovery_read" {
  scope              = "/subscriptions/${var.subscription_id}"
  role_definition_id = azurerm_role_definition.discovery_read.role_definition_resource_id
  principal_id       = azurerm_linux_function_app.discovery.identity[0].principal_id
}
