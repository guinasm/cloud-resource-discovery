"""Azure Virtual Machine collector - equivalent of `aws.ec2.instance`.

`ComputeManagementClient.virtual_machines.list_all()` returns an `ItemPaged`
iterator that walks every page itself; unlike boto3, there is no explicit
paginator object to drive.
"""

from __future__ import annotations

from typing import Any

from azure.mgmt.compute import ComputeManagementClient

from crd.core.models.resource import Resource
from crd.providers.azure.collectors._util import provenance, require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext


class VirtualMachineCollector:
    """Collects Virtual Machines as `Resource`s with `resource_type="virtual_machine"`."""

    name = "azure.compute.virtual_machine"
    service = "compute"

    def collect(self, context: AzureCollectionContext) -> list[Resource]:
        """Return every VM visible to the credential, across all regions."""
        client = ComputeManagementClient(context.credential, require_subscription_id(context))
        return [self._normalize(vm, context) for vm in client.virtual_machines.list_all()]

    def _normalize(self, vm: Any, context: AzureCollectionContext) -> Resource:
        """Map one raw `VirtualMachine` entry into a `Resource`."""
        network_interfaces = [
            nic.id for nic in (vm.network_profile.network_interfaces if vm.network_profile else [])
        ]
        pricing_model = "spot" if vm.priority == "Spot" else "pay-as-you-go"
        return Resource(
            provider="azure",
            service=self.service,
            resource_type="virtual_machine",
            resource_id=vm.name,
            name=vm.name,
            native_id=vm.id,
            region=vm.location,
            account=context.account,
            tags=vm.tags or {},
            metadata={
                "vm_size": vm.hardware_profile.vm_size if vm.hardware_profile else None,
                "os_type": (
                    vm.storage_profile.os_disk.os_type
                    if vm.storage_profile and vm.storage_profile.os_disk
                    else None
                ),
                "provisioning_state": vm.provisioning_state,
                "network_interface_ids": network_interfaces,
                "pricing_model": pricing_model,
            },
            provenance=provenance(self.name),
        )
