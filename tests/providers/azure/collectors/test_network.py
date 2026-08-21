from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.network import (
    NetworkSecurityGroupCollector,
    SubnetCollector,
    VirtualNetworkCollector,
)
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.collectors.network.NetworkManagementClient")
    return client_cls.return_value


def _subnet(name: str, **overrides: object) -> SimpleNamespace:
    base = dict(
        id=f"/subscriptions/sub/.../subnets/{name}",
        name=name,
        address_prefix="10.0.1.0/24",
        network_security_group=None,
        provisioning_state="Succeeded",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _vnet(
    name: str, subnets: list[SimpleNamespace] | None = None, **overrides: object
) -> SimpleNamespace:
    vnet_id = (
        f"/subscriptions/sub/resourceGroups/rg/providers/Microsoft.Network/virtualNetworks/{name}"
    )
    base = dict(
        id=vnet_id,
        name=name,
        location="eastus",
        tags={"env": "prod"},
        provisioning_state="Succeeded",
        address_space=SimpleNamespace(address_prefixes=["10.0.0.0/16"]),
        subnets=subnets or [],
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class TestVirtualNetworkCollector:
    def test_collect_returns_empty_list_when_no_vnets(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.virtual_networks.list_all.return_value = []

        assert VirtualNetworkCollector().collect(azure_context) == []

    def test_collect_normalizes_vnet_fields(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.virtual_networks.list_all.return_value = [_vnet("core-vnet", [_subnet("a")])]

        [resource] = VirtualNetworkCollector().collect(azure_context)

        assert resource.resource_type == "virtual_network"
        assert resource.resource_id == "core-vnet"
        assert resource.metadata["address_prefixes"] == ["10.0.0.0/16"]
        assert resource.metadata["subnet_count"] == 1

    def test_collect_propagates_client_errors(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.virtual_networks.list_all.side_effect = RuntimeError("throttled")

        with pytest.raises(RuntimeError):
            VirtualNetworkCollector().collect(azure_context)


class TestSubnetCollector:
    def test_collect_returns_empty_list_when_no_vnets(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.virtual_networks.list_all.return_value = []

        assert SubnetCollector().collect(azure_context) == []

    def test_collect_reads_subnets_embedded_in_each_vnet(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        nsg_ref = SimpleNamespace(id="/subscriptions/sub/.../networkSecurityGroups/web-nsg")
        subnet = _subnet("public-a", network_security_group=nsg_ref)
        mock_client.virtual_networks.list_all.return_value = [_vnet("core-vnet", [subnet])]

        [resource] = SubnetCollector().collect(azure_context)

        assert resource.resource_type == "subnet"
        assert resource.resource_id == "public-a"
        assert resource.region == "eastus"  # inherited from the parent VNet.
        assert resource.tags == {}
        assert resource.metadata["virtual_network_name"] == "core-vnet"
        assert resource.metadata["network_security_group_id"] == nsg_ref.id

    def test_collect_aggregates_subnets_across_multiple_vnets(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.virtual_networks.list_all.return_value = [
            _vnet("vnet-a", [_subnet("a1"), _subnet("a2")]),
            _vnet("vnet-b", [_subnet("b1")]),
        ]

        resources = SubnetCollector().collect(azure_context)

        assert {r.resource_id for r in resources} == {"a1", "a2", "b1"}


class TestNetworkSecurityGroupCollector:
    def test_collect_returns_empty_list_when_no_nsgs(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.network_security_groups.list_all.return_value = []

        assert NetworkSecurityGroupCollector().collect(azure_context) == []

    def test_collect_counts_inbound_and_outbound_rules(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        nsg = SimpleNamespace(
            id="/subscriptions/sub/.../networkSecurityGroups/web-nsg",
            name="web-nsg",
            location="eastus",
            tags={},
            provisioning_state="Succeeded",
            security_rules=[
                SimpleNamespace(direction="Inbound"),
                SimpleNamespace(direction="Inbound"),
                SimpleNamespace(direction="Outbound"),
            ],
            default_security_rules=[SimpleNamespace(direction="Inbound")],
        )
        mock_client.network_security_groups.list_all.return_value = [nsg]

        [resource] = NetworkSecurityGroupCollector().collect(azure_context)

        assert resource.resource_type == "network_security_group"
        assert resource.metadata["inbound_rule_count"] == 2
        assert resource.metadata["outbound_rule_count"] == 1
        assert resource.metadata["default_rule_count"] == 1
