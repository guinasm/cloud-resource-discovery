from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.collectors.rbac import RoleAssignmentCollector, RoleDefinitionCollector
from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def mock_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.azure.collectors.rbac.AuthorizationManagementClient")
    return client_cls.return_value


class TestRoleDefinitionCollector:
    def test_collect_returns_empty_list_when_no_custom_roles(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.role_definitions.list.return_value = []

        assert RoleDefinitionCollector().collect(azure_context) == []

    def test_collect_requests_only_custom_roles(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.role_definitions.list.return_value = []

        RoleDefinitionCollector().collect(azure_context)

        mock_client.role_definitions.list.assert_called_once_with(
            f"/subscriptions/{azure_context.account}", filter="type eq 'CustomRole'"
        )

    def test_collect_normalizes_role_definition_fields(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        definition = SimpleNamespace(
            id="/subscriptions/sub/providers/Microsoft.Authorization/roleDefinitions/guid-1",
            name="guid-1",
            role_name="crd-discovery-read",
            description="Read-only access for CRD",
            role_type="CustomRole",
            permissions=[SimpleNamespace(actions=["Microsoft.Compute/virtualMachines/read"])],
            assignable_scopes=["/subscriptions/sub"],
        )
        mock_client.role_definitions.list.return_value = [definition]

        [resource] = RoleDefinitionCollector().collect(azure_context)

        assert resource.resource_type == "role_definition"
        assert resource.resource_id == "guid-1"
        assert resource.name == "crd-discovery-read"
        assert resource.region is None
        assert resource.tags == {}
        assert resource.metadata["action_count"] == 1


class TestRoleAssignmentCollector:
    def test_collect_returns_empty_list_when_no_assignments(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.role_assignments.list_for_subscription.return_value = []

        assert RoleAssignmentCollector().collect(azure_context) == []

    def test_collect_normalizes_role_assignment_fields(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        role_definition_id = (
            "/subscriptions/sub/providers/Microsoft.Authorization/roleDefinitions/guid-1"
        )
        assignment = SimpleNamespace(
            id="/subscriptions/sub/providers/Microsoft.Authorization/roleAssignments/guid-2",
            name="guid-2",
            scope="/subscriptions/sub/resourceGroups/rg",
            role_definition_id=role_definition_id,
            principal_id="principal-guid",
            principal_type="ServicePrincipal",
        )
        mock_client.role_assignments.list_for_subscription.return_value = [assignment]

        [resource] = RoleAssignmentCollector().collect(azure_context)

        assert resource.resource_type == "role_assignment"
        assert resource.resource_id == "guid-2"
        assert resource.name is None
        assert resource.metadata["principal_id"] == "principal-guid"
        assert resource.metadata["resource_group"] == "rg"

    def test_collect_propagates_client_errors(
        self, azure_context: AzureCollectionContext, mock_client: SimpleNamespace
    ) -> None:
        mock_client.role_assignments.list_for_subscription.side_effect = RuntimeError("denied")

        with pytest.raises(RuntimeError):
            RoleAssignmentCollector().collect(azure_context)
