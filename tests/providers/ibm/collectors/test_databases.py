from __future__ import annotations

import pytest
from pytest_mock import MockerFixture

from crd.providers.ibm.collectors.databases import DatabaseInstanceCollector
from crd.providers.ibm.provider import IbmCollectionContext


def _patch_instances(mocker: MockerFixture, instances: list[dict]) -> MockerFixture:
    return mocker.patch(
        "crd.providers.ibm.collectors.databases.list_resource_instances_by_prefix",
        return_value=instances,
    )


def test_collect_returns_empty_list_when_no_instances(
    ibm_context: IbmCollectionContext, mocker: MockerFixture
) -> None:
    _patch_instances(mocker, [])

    assert DatabaseInstanceCollector().collect(ibm_context) == []


def test_collect_requests_the_databases_service_prefix(
    ibm_context: IbmCollectionContext, mocker: MockerFixture
) -> None:
    listing = _patch_instances(mocker, [])

    DatabaseInstanceCollector().collect(ibm_context)

    listing.assert_called_once_with(ibm_context, "databases-for-")


def test_collect_normalizes_instance_fields_and_derives_engine_from_crn(
    ibm_context: IbmCollectionContext, mocker: MockerFixture
) -> None:
    _patch_instances(
        mocker,
        [
            {
                "guid": "guid-1",
                "name": "my-postgres",
                "crn": (
                    "crn:v1:bluemix:public:databases-for-postgresql:us-south:a/account:guid-1::"
                ),
                "region_id": "us-south",
                "state": "active",
                "resource_plan_id": "plan-1",
                "resource_group_id": "rg-1",
                "created_at": "2026-01-01T00:00:00Z",
                "locked": False,
            }
        ],
    )

    [resource] = DatabaseInstanceCollector().collect(ibm_context)

    assert resource.service == "databases"
    assert resource.resource_type == "instance"
    assert resource.region == "us-south"
    assert resource.metadata["engine"] == "postgresql"


def test_collect_propagates_client_errors(
    ibm_context: IbmCollectionContext, mocker: MockerFixture
) -> None:
    mocker.patch(
        "crd.providers.ibm.collectors.databases.list_resource_instances_by_prefix",
        side_effect=RuntimeError("throttled"),
    )

    with pytest.raises(RuntimeError):
        DatabaseInstanceCollector().collect(ibm_context)
