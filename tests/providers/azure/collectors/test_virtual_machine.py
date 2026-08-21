from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.virtual_machine import VirtualMachineCollector
from crd.providers.azure.provider import AzureCollectionContext


def _vm(name: str, **overrides: object) -> SimpleNamespace:
    vm_id = (
        f"/subscriptions/sub/resourceGroups/rg/providers/Microsoft.Compute/virtualMachines/{name}"
    )
    base = dict(
        id=vm_id,
        name=name,
        location="eastus",
        tags={"env": "prod"},
        priority=None,
        provisioning_state="Succeeded",
        hardware_profile=SimpleNamespace(vm_size="Standard_D2s_v3"),
        storage_profile=SimpleNamespace(os_disk=SimpleNamespace(os_type="Linux")),
        network_profile=SimpleNamespace(network_interfaces=[SimpleNamespace(id="nic-1")]),
    )
    base.update(overrides)
    return SimpleNamespace(**base)


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch(
        "crd.providers.azure.collectors.virtual_machine.ComputeManagementClient"
    )
    return client_cls.return_value


def test_collect_returns_empty_list_when_no_vms(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.virtual_machines.list_all.return_value = []

    assert VirtualMachineCollector().collect(azure_context) == []


def test_collect_normalizes_vm_fields(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.virtual_machines.list_all.return_value = [_vm("api-prod")]

    [resource] = VirtualMachineCollector().collect(azure_context)

    assert resource.provider == "azure"
    assert resource.service == "compute"
    assert resource.resource_type == "virtual_machine"
    assert resource.resource_id == "api-prod"
    assert resource.region == "eastus"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["vm_size"] == "Standard_D2s_v3"
    assert resource.metadata["os_type"] == "Linux"
    assert resource.metadata["pricing_model"] == "pay-as-you-go"
    assert resource.metadata["network_interface_ids"] == ["nic-1"]


def test_collect_flags_spot_pricing_model(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.virtual_machines.list_all.return_value = [_vm("spot-worker", priority="Spot")]

    [resource] = VirtualMachineCollector().collect(azure_context)

    assert resource.metadata["pricing_model"] == "spot"


def test_collect_aggregates_multiple_vms(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.virtual_machines.list_all.return_value = [_vm("vm-1"), _vm("vm-2")]

    resources = VirtualMachineCollector().collect(azure_context)

    assert {r.resource_id for r in resources} == {"vm-1", "vm-2"}


def test_collect_propagates_client_errors(
    azure_context: AzureCollectionContext, mock_client: SimpleNamespace
) -> None:
    mock_client.virtual_machines.list_all.side_effect = RuntimeError("throttled")

    with pytest.raises(RuntimeError):
        VirtualMachineCollector().collect(azure_context)
