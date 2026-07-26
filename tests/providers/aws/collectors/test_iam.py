from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.iam import (
    IamPolicyCollector,
    IamRoleCollector,
    IamUserCollector,
)
from crd.providers.aws.provider import AwsCollectionContext


class TestIamRoleCollector:
    def test_collect_returns_empty_list_when_no_roles(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [{"Roles": []}]

        assert IamRoleCollector().collect(aws_context) == []

    def test_collect_normalizes_role_and_fetches_tags(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {
                "Roles": [
                    {
                        "RoleName": "app-role",
                        "Arn": "arn:aws:iam::123456789012:role/app-role",
                        "Path": "/",
                        "MaxSessionDuration": 3600,
                    }
                ]
            }
        ]
        client.list_role_tags.return_value = {"Tags": [{"Key": "team", "Value": "platform"}]}

        [resource] = IamRoleCollector().collect(aws_context)

        assert resource.resource_type == "role"
        assert resource.resource_id == "app-role"
        assert resource.native_id == "arn:aws:iam::123456789012:role/app-role"
        assert resource.region is None
        assert resource.tags == {"team": "platform"}
        assert resource.metadata["max_session_duration"] == 3600

    def test_collect_propagates_client_errors(self, aws_context: AwsCollectionContext) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.side_effect = ClientError(
            {"Error": {"Code": "Throttling", "Message": "slow down"}}, "ListRoles"
        )

        with pytest.raises(ClientError):
            IamRoleCollector().collect(aws_context)


class TestIamUserCollector:
    def test_collect_returns_empty_list_when_no_users(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [{"Users": []}]

        assert IamUserCollector().collect(aws_context) == []

    def test_collect_normalizes_user_and_fetches_tags(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {
                "Users": [
                    {
                        "UserName": "jane",
                        "Arn": "arn:aws:iam::123456789012:user/jane",
                        "Path": "/",
                    }
                ]
            }
        ]
        client.list_user_tags.return_value = {"Tags": []}

        [resource] = IamUserCollector().collect(aws_context)

        assert resource.resource_type == "user"
        assert resource.resource_id == "jane"
        assert resource.tags == {}


class TestIamPolicyCollector:
    def test_collect_only_requests_customer_managed_policies(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [{"Policies": []}]

        IamPolicyCollector().collect(aws_context)

        client.get_paginator.return_value.paginate.assert_called_once_with(Scope="Local")

    def test_collect_normalizes_policy_and_fetches_tags(
        self, aws_context: AwsCollectionContext
    ) -> None:
        client = aws_context.session.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {
                "Policies": [
                    {
                        "PolicyName": "app-policy",
                        "Arn": "arn:aws:iam::123456789012:policy/app-policy",
                        "Path": "/",
                        "DefaultVersionId": "v1",
                        "AttachmentCount": 2,
                    }
                ]
            }
        ]
        client.list_policy_tags.return_value = {"Tags": [{"Key": "env", "Value": "prod"}]}

        [resource] = IamPolicyCollector().collect(aws_context)

        assert resource.resource_type == "policy"
        assert resource.resource_id == "app-policy"
        assert resource.tags == {"env": "prod"}
        assert resource.metadata["attachment_count"] == 2
