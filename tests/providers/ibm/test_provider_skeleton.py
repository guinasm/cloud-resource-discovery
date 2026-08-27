from __future__ import annotations

from pytest_mock import MockerFixture

from crd.core.registry import CollectorRegistry
from crd.providers.ibm.bootstrap import build_ibm_collectors, register_ibm_collectors
from crd.providers.ibm.provider import IbmCollectionContext, IbmDiscoveryProvider


def test_build_ibm_collectors_returns_the_registered_collectors() -> None:
    names = {collector.name for collector in build_ibm_collectors()}

    assert names == {
        "ibm.vpc.instance",
        "ibm.vpc.vpc",
        "ibm.vpc.subnet",
        "ibm.vpc.security_group",
        "ibm.vpc.load_balancer",
        "ibm.cos.instance",
        "ibm.iam.access_group",
        "ibm.iam.service_id",
        "ibm.iam.policy",
        "ibm.databases.instance",
        "ibm.cloudant.instance",
        "ibm.event_streams.instance",
    }


def test_register_ibm_collectors_populates_the_registry() -> None:
    registry = register_ibm_collectors(CollectorRegistry())

    assert len(registry) == 12


def test_provider_build_context_uses_the_built_authenticator(mocker: MockerFixture) -> None:
    fake_authenticator = mocker.Mock(name="Authenticator")
    mocker.patch("crd.providers.ibm.provider.build_authenticator", return_value=fake_authenticator)
    provider = IbmDiscoveryProvider(collectors=[])

    context = provider.build_context(run_id="run-1", region="us-south", account="account-1")

    assert isinstance(context, IbmCollectionContext)
    assert context.run_id == "run-1"
    assert context.account == "account-1"
    assert context.authenticator is fake_authenticator


def test_provider_name_is_stable() -> None:
    assert IbmDiscoveryProvider(collectors=[]).name == "ibm"


def test_build_collectors_returns_what_was_injected() -> None:
    class FakeCollector:
        name = "ibm.fake"
        service = "fake"

        def collect(self, context: object) -> list[object]:
            return []

    collector = FakeCollector()
    provider = IbmDiscoveryProvider(collectors=[collector])

    assert provider.build_collectors() == [collector]
