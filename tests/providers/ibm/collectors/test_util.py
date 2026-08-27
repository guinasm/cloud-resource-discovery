from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.core.errors import ConfigurationError
from crd.providers.ibm.collectors._util import (
    list_resource_instances_by_prefix,
    require_account_id,
    require_region,
    vpc_service_url,
)
from crd.providers.ibm.provider import IbmCollectionContext


def test_require_account_id_returns_the_account(ibm_context: IbmCollectionContext) -> None:
    assert require_account_id(ibm_context) == ibm_context.account


def test_require_account_id_raises_when_unset(ibm_context: IbmCollectionContext) -> None:
    context = ibm_context.model_copy(update={"account": None})

    with pytest.raises(ConfigurationError):
        require_account_id(context)


def test_require_region_returns_the_region(ibm_context: IbmCollectionContext) -> None:
    assert require_region(ibm_context) == ibm_context.region


def test_require_region_raises_when_unset(ibm_context: IbmCollectionContext) -> None:
    context = ibm_context.model_copy(update={"region": None})

    with pytest.raises(ConfigurationError):
        require_region(context)


def test_vpc_service_url_is_region_scoped() -> None:
    assert vpc_service_url("us-south") == "https://us-south.iaas.cloud.ibm.com/v1"


@pytest.fixture
def mock_pager(mocker: MockerFixture) -> SimpleNamespace:
    mocker.patch("crd.providers.ibm.collectors._util.ResourceControllerV2")
    pager_cls = mocker.patch("crd.providers.ibm.collectors._util.ResourceInstancesPager")
    return pager_cls.return_value


def test_list_resource_instances_by_prefix_filters_on_the_crn_service_name_segment(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = [
        {"crn": "crn:v1:bluemix:public:cloud-object-storage:global:a/acct:guid-1::"},
        {"crn": "crn:v1:bluemix:public:databases-for-postgresql:us-south:a/acct:guid-2::"},
        {"crn": "crn:v1:bluemix:public:cloud-object-storage:global:a/acct:guid-3::"},
    ]

    result = list_resource_instances_by_prefix(ibm_context, "cloud-object-storage")

    assert [instance["crn"] for instance in result] == [
        "crn:v1:bluemix:public:cloud-object-storage:global:a/acct:guid-1::",
        "crn:v1:bluemix:public:cloud-object-storage:global:a/acct:guid-3::",
    ]


def test_list_resource_instances_by_prefix_returns_empty_list_when_nothing_matches(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = [
        {"crn": "crn:v1:bluemix:public:databases-for-postgresql:us-south:a/acct:guid-2::"},
    ]

    assert list_resource_instances_by_prefix(ibm_context, "cloud-object-storage") == []


def test_list_resource_instances_by_prefix_tolerates_missing_crn(
    ibm_context: IbmCollectionContext, mock_pager: SimpleNamespace
) -> None:
    mock_pager.get_all.return_value = [{"guid": "guid-1"}]

    assert list_resource_instances_by_prefix(ibm_context, "cloud-object-storage") == []
