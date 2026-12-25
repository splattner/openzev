import pytest

from testing import factories

from ..test_helpers import issued_invoice, payable_participant, payable_zev


@pytest.fixture
def owner():
    return factories.OwnerFactory()


@pytest.fixture
def zev(owner):
    return payable_zev(owner)


@pytest.fixture
def invoice(zev):
    return issued_invoice(payable_participant(zev), "100.00")


@pytest.fixture
def foreign_invoice():
    """An invoice of a community on the same account that somebody else manages."""
    return issued_invoice(payable_participant(payable_zev(factories.OwnerFactory(), name="Fremd")), "80.00")


@pytest.fixture
def client(api_client, owner):
    from testing.helpers import authenticate
    authenticate(api_client, owner)
    return api_client
