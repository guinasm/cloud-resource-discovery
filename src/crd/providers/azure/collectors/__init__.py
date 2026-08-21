"""Azure collectors - the AWS Phase 1 set, mapped to Azure equivalents.

`virtual_machine.VirtualMachineCollector`, `network.VirtualNetworkCollector`,
`network.SubnetCollector`, `network.NetworkSecurityGroupCollector`,
`storage.StorageAccountCollector`, `rbac.RoleDefinitionCollector`,
`rbac.RoleAssignmentCollector`, `function_app.FunctionAppCollector`,
`sql_database.SqlDatabaseCollector`, `load_balancer.LoadBalancerCollector`,
`cosmos_db.CosmosDbAccountCollector`, `service_bus.ServiceBusQueueCollector`,
`service_bus.ServiceBusTopicCollector`. Service-equivalence rationale and
known gaps (no Entra ID users/groups, SQL Database only, Load Balancer only)
are documented in docs/ADR-006-azure-provider.md and TODO.md. To add
another, follow the same recipe as docs/CONTRIBUTING.md's AWS one: isolate
the Azure SDK calls here, register in `crd.providers.azure.bootstrap`.
"""
