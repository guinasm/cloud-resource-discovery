from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.providers.ibm.collectors.iam import (
    AccessGroupCollector,
    PolicyCollector,
    ServiceIdCollector,
)
from crd.providers.ibm.provider import IbmCollectionContext


@pytest.fixture
def mock_access_group_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.iam.IamAccessGroupsV2")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.iam.AccessGroupsPager")
    return pager_cls.return_value


@pytest.fixture
def mock_identity_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.ibm.collectors.iam.IamIdentityV1")
    return client_cls.return_value


@pytest.fixture
def mock_policy_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors.iam.IamPolicyManagementV1")
    pager_cls = mocker.patch("crd.providers.ibm.collectors.iam.PoliciesPager")
    return pager_cls.return_value


class TestAccessGroupCollector:
    def test_collect_returns_empty_list_when_no_groups(
        self, ibm_context: IbmCollectionContext, mock_access_group_pager: SimpleNamespace
    ) -> None:
        mock_access_group_pager.get_all.return_value = []

        assert AccessGroupCollector().collect(ibm_context) == []

    def test_collect_normalizes_access_group_fields(
        self, ibm_context: IbmCollectionContext, mock_access_group_pager: SimpleNamespace
    ) -> None:
        mock_access_group_pager.get_all.return_value = [
            {
                "id": "AccessGroupId-1",
                "name": "Developers",
                "description": "Dev team access",
                "href": "https://iam.cloud.ibm.com/v2/groups/AccessGroupId-1",
                "is_federated": False,
                "created_at": "2026-01-01T00:00:00Z",
            }
        ]

        [resource] = AccessGroupCollector().collect(ibm_context)

        assert resource.provider == "ibm"
        assert resource.service == "iam"
        assert resource.resource_type == "access_group"
        assert resource.resource_id == "AccessGroupId-1"
        assert resource.region is None
        assert resource.metadata["description"] == "Dev team access"

    def test_collect_propagates_client_errors(
        self, ibm_context: IbmCollectionContext, mock_access_group_pager: SimpleNamespace
    ) -> None:
        mock_access_group_pager.get_all.side_effect = RuntimeError("denied")

        with pytest.raises(RuntimeError):
            AccessGroupCollector().collect(ibm_context)


class TestServiceIdCollector:
    def test_collect_returns_empty_list_when_no_service_ids(
        self, ibm_context: IbmCollectionContext, mock_identity_client: SimpleNamespace
    ) -> None:
        mock_identity_client.list_service_ids.return_value.get_result.return_value = {
            "serviceids": []
        }

        assert ServiceIdCollector().collect(ibm_context) == []

    def test_collect_normalizes_service_id_fields(
        self, ibm_context: IbmCollectionContext, mock_identity_client: SimpleNamespace
    ) -> None:
        mock_identity_client.list_service_ids.return_value.get_result.return_value = {
            "serviceids": [
                {
                    "id": "ServiceId-1",
                    "name": "ci-deployer",
                    "crn": "crn:v1:bluemix:public:iam-identity::a/account::serviceid:ServiceId-1",
                    "description": "CI deploy identity",
                    "locked": False,
                    "created_at": "2026-01-01T00:00:00Z",
                }
            ]
        }

        [resource] = ServiceIdCollector().collect(ibm_context)

        assert resource.resource_type == "service_id"
        assert resource.resource_id == "ServiceId-1"
        assert resource.region is None
        assert resource.metadata["description"] == "CI deploy identity"

    def test_collect_follows_pagetoken_across_pages(
        self, ibm_context: IbmCollectionContext, mock_identity_client: SimpleNamespace
    ) -> None:
        first_page = {
            "serviceids": [{"id": "sid-1", "name": "one", "crn": "crn:...:sid-1"}],
            "next": "https://iam.cloud.ibm.com/v1/serviceids?pagetoken=abc",
        }
        second_page = {
            "serviceids": [{"id": "sid-2", "name": "two", "crn": "crn:...:sid-2"}],
        }
        mock_identity_client.list_service_ids.return_value.get_result.side_effect = [
            first_page,
            second_page,
        ]

        resources = ServiceIdCollector().collect(ibm_context)

        assert [r.resource_id for r in resources] == ["sid-1", "sid-2"]
        assert mock_identity_client.list_service_ids.call_count == 2
        second_call_kwargs = mock_identity_client.list_service_ids.call_args_list[1].kwargs
        assert second_call_kwargs["pagetoken"] == "abc"

    def test_collect_propagates_client_errors(
        self, ibm_context: IbmCollectionContext, mock_identity_client: SimpleNamespace
    ) -> None:
        mock_identity_client.list_service_ids.side_effect = RuntimeError("throttled")

        with pytest.raises(RuntimeError):
            ServiceIdCollector().collect(ibm_context)


class TestPolicyCollector:
    def test_collect_returns_empty_list_when_no_policies(
        self, ibm_context: IbmCollectionContext, mock_policy_pager: SimpleNamespace
    ) -> None:
        mock_policy_pager.get_all.return_value = []

        assert PolicyCollector().collect(ibm_context) == []

    def test_collect_normalizes_policy_fields(
        self, ibm_context: IbmCollectionContext, mock_policy_pager: SimpleNamespace
    ) -> None:
        mock_policy_pager.get_all.return_value = [
            {
                "id": "Policy-1",
                "type": "access",
                "state": "active",
                "href": "https://iam.cloud.ibm.com/v1/policies/Policy-1",
                "roles": [{"role_id": "crn:v1:bluemix:public:iam::::role:Viewer"}],
                "subjects": [{"attributes": [{"name": "iam_id", "value": "IBMid-1"}]}],
                "resources": [
                    {"attributes": [{"name": "serviceName", "value": "cloud-object-storage"}]}
                ],
                "created_at": "2026-01-01T00:00:00Z",
            }
        ]

        [resource] = PolicyCollector().collect(ibm_context)

        assert resource.resource_type == "policy"
        assert resource.resource_id == "Policy-1"
        assert resource.name is None
        assert resource.metadata["type"] == "access"
        assert resource.metadata["role_ids"] == ["crn:v1:bluemix:public:iam::::role:Viewer"]
        assert resource.metadata["subject_count"] == 1
        assert resource.metadata["resource_count"] == 1

    def test_collect_propagates_client_errors(
        self, ibm_context: IbmCollectionContext, mock_policy_pager: SimpleNamespace
    ) -> None:
        mock_policy_pager.get_all.side_effect = RuntimeError("throttled")

        with pytest.raises(RuntimeError):
            PolicyCollector().collect(ibm_context)
