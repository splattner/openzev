"""Configuring a statutory premium feed-in tariff through the tariff API.

Billing itself is covered in ``invoices/test_dynamic_pricing.py``; these only
need sources and a tariff, no readings.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from invoices.models import InvoiceDynamicSourceEvidence
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, FeedInPricingMode, FeedInRole, Tariff, TariffCategory
from testing import factories

pytestmark = pytest.mark.django_db

MONTHLY_URL = "https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv"


def make_source(**fields) -> DynamicTariffSource:
    return DynamicTariffSource.objects.create(**{"label": "Price source", **fields})


def reference_source(technology="pv", url=QUARTERLY_URL) -> DynamicTariffSource:
    return make_source(
        api_version=DynamicApiVersion.BFE_RMP, tariff_type=EnergyType.FEED_IN,
        url=url, tariff_name=technology,
    )


@pytest.fixture
def sources():
    market = DynamicTariffSource(
        label="Synthetic BFE day-ahead prices", url="https://example.invalid/bfe-market-prices",
        api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN, enabled=False,
    )
    # Only the BFE importer (Phase C) may create this source; tests bypass the gate.
    DynamicTariffSource.objects.bulk_create([market])
    return market, reference_source()


def feed_in_tariff(market, reference, *, premium=True, **fields) -> Tariff:
    pricing = (
        {"dynamic_source": market, "feed_in_pricing_mode": FeedInPricingMode.STATUTORY_PREMIUM,
         "rmp_source": reference}
        if premium
        # A transitional plant (Art. 80c EnV): the quarterly reference with a floor.
        else {"dynamic_source": reference}
    )
    return Tariff.objects.create(**{
        "name": "Export", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.FEED_IN, "valid_from": date(2027, 1, 1),
        "minimum_price_chf_per_kwh": Decimal("0.06000"), **pricing, **fields,
        "zev": fields.get("zev") or factories.ZevFactory(),
    })


def static_feed_in(zev, name="HKN", *, valid_from=date(2027, 1, 1), role=FeedInRole.BASE, **fields) -> Tariff:
    """A fixed-price feed-in tariff; its price bands do not matter to these checks."""
    return Tariff.objects.create(
        zev=zev, name=name, category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
        energy_type=EnergyType.FEED_IN, valid_from=valid_from, feed_in_role=role, **fields,
    )


@pytest.fixture
def premium_tariff(sources) -> Tariff:
    return feed_in_tariff(*sources)


def error_codes(response) -> set[tuple[str | None, str]]:
    return {(entry["field"], entry["code"]) for entry in response.json()["validation_errors"]}


@pytest.mark.parametrize(("change", "field", "code"), [
    pytest.param(
        lambda: {"rmp_source": str(reference_source(url=MONTHLY_URL).pk)},
        "rmp_source", "premium_quarterly_source", id="monthly-reference",
    ),
    pytest.param(
        lambda: {"dynamic_source": str(make_source(
            url="https://api.bkw.ch/api/dyntariffs/v1/Tariffs/energyreturn", tariff_type=EnergyType.FEED_IN,
        ).pk)},
        "dynamic_source", "premium_market_source", id="dso-market-price",
    ),
    pytest.param(
        lambda: {"feed_in_pricing_mode": FeedInPricingMode.FLOOR},
        "rmp_source", "rmp_source_mode", id="floor-with-reference",
    ),
    pytest.param(
        lambda: {"minimum_price_chf_per_kwh": None},
        "minimum_price_chf_per_kwh", "premium_minimum_required", id="no-minimum",
    ),
])
def test_invalid_premium_configuration_is_a_field_error(premium_tariff, admin_client, change, field, code):
    response = admin_client.patch(f"/api/v1/tariffs/tariffs/{premium_tariff.pk}/", change(), format="json")

    assert response.status_code == 400, response.data
    assert (field, code) in error_codes(response)
    premium_tariff.refresh_from_db()
    assert premium_tariff.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM


def test_statutory_premium_is_limited_to_feed_in_energy(premium_tariff):
    premium_tariff.energy_type = EnergyType.GRID

    with pytest.raises(ValidationError) as error:
        premium_tariff.full_clean()

    assert error.value.error_dict["feed_in_pricing_mode"][0].code == "premium_feed_in_only"


def test_market_price_source_waits_for_the_bfe_importer():
    with pytest.raises(ValidationError) as error:
        make_source(
            url="https://example.invalid/bfe-market-prices",
            api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN,
        )

    assert error.value.error_dict["api_version"][0].code == "bfe_market_price_unavailable"


def test_premium_fields_are_written_through_the_tariff_api(sources, admin_client):
    market, reference = sources
    created = admin_client.post("/api/v1/tariffs/tariffs/", {
        "zev": str(factories.ZevFactory().pk), "name": "Statutory feed-in",
        "category": TariffCategory.ENERGY, "billing_mode": BillingMode.ENERGY,
        "energy_type": EnergyType.FEED_IN, "valid_from": "2027-01-01",
        "dynamic_source": str(market.pk), "feed_in_pricing_mode": FeedInPricingMode.STATUTORY_PREMIUM,
        "rmp_source": str(reference.pk), "minimum_price_chf_per_kwh": "0.06000",
    }, format="json")

    assert created.status_code == 201, created.data
    body = created.json()
    assert (body["feed_in_pricing_mode"], body["rmp_source"], body["minimum_price_chf_per_kwh"]) == (
        FeedInPricingMode.STATUTORY_PREMIUM, str(reference.pk), "0.06000",
    )

    # The reference series is the plant's technology setting; until a premium
    # is billed, correcting it is an ordinary edit.
    hydro = reference_source("wasserkraft")
    updated = admin_client.patch(
        f"/api/v1/tariffs/tariffs/{body['id']}/", {"rmp_source": str(hydro.pk)}, format="json",
    )
    assert updated.status_code == 200, updated.data
    assert updated.json()["rmp_source"] == str(hydro.pk)


def test_billed_premium_tariff_keeps_its_reference_source(premium_tariff, admin_client):
    reference_id = premium_tariff.rmp_source_id
    invoice = factories.InvoiceFactory(
        zev=premium_tariff.zev, period_start="2027-01-01", period_end="2027-01-31", status="approved",
    )
    # Keep only the reference-price evidence, so each refusal below comes from rmp_source.
    InvoiceDynamicSourceEvidence.objects.filter(invoice=invoice).exclude(source_id=reference_id).delete()
    url = f"/api/v1/tariffs/tariffs/{premium_tariff.pk}/"

    for change in (
        {"rmp_source": str(reference_source("wasserkraft").pk)},
        {"feed_in_pricing_mode": FeedInPricingMode.FLOOR, "rmp_source": None},
    ):
        response = admin_client.patch(url, change, format="json")
        assert response.status_code == 400, response.data
        assert ("rmp_source", "billed_source_change") in error_codes(response)
    deleted = admin_client.delete(url)
    assert deleted.status_code == 400, deleted.data
    assert (None, "billed_delete") in error_codes(deleted)

    premium_tariff.refresh_from_db()
    assert (premium_tariff.feed_in_pricing_mode, premium_tariff.rmp_source_id) == (
        FeedInPricingMode.STATUTORY_PREMIUM, reference_id,
    )


@pytest.mark.parametrize(("premium", "action", "data", "minimum"), [
    pytest.param(True, "new-version", {"valid_from": "2027-04-01", "minimum_price_chf_per_kwh": "0.05000"},
                 "0.05000", id="premium-new-version-with-override"),
    pytest.param(True, "duplicate", {"name": "Another export tariff", "valid_from": "2027-04-01"},
                 "0.06000", id="premium-duplicate"),
    pytest.param(False, "new-version", {"valid_from": "2027-04-01"}, "0.06000", id="floor-new-version"),
    pytest.param(False, "duplicate", {"name": "Another export tariff", "valid_from": "2027-04-01"},
                 "0.06000", id="floor-duplicate"),
])
def test_tariff_copy_keeps_its_feed_in_pricing(sources, admin_client, premium, action, data, minimum):
    # A duplicate is a second base remuneration, so a premium one must start after its source ends.
    tariff = feed_in_tariff(*sources, premium=premium, valid_to=date(2027, 3, 31) if action == "duplicate" else None)

    response = admin_client.post(f"/api/v1/tariffs/tariffs/{tariff.pk}/{action}/", data, format="json")

    assert response.status_code == 201, response.data
    body = response.json()
    assert (body["feed_in_pricing_mode"], body["rmp_source"], body["minimum_price_chf_per_kwh"]) == (
        tariff.feed_in_pricing_mode, str(tariff.rmp_source_id) if premium else None, minimum,
    )


@pytest.mark.parametrize(("sent", "role"), [
    pytest.param({}, FeedInRole.BASE, id="default"),
    pytest.param({"feed_in_role": FeedInRole.ADD_ON}, FeedInRole.ADD_ON, id="add-on"),
])
def test_feed_in_role_is_written_through_the_tariff_api(admin_client, sent, role):
    created = admin_client.post("/api/v1/tariffs/tariffs/", {
        "zev": str(factories.ZevFactory().pk), "name": "HKN", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.FEED_IN, "valid_from": "2027-01-01",
        **sent,
    }, format="json")

    assert created.status_code == 201, created.data
    assert created.json()["feed_in_role"] == role


@pytest.mark.parametrize("fields", [
    pytest.param({"energy_type": EnergyType.GRID}, id="grid-energy"),
    pytest.param(
        {"billing_mode": BillingMode.MONTHLY_FEE, "energy_type": None, "fixed_price_chf": Decimal("5.00")},
        id="monthly-fee",
    ),
])
def test_add_on_is_limited_to_feed_in_energy(fields):
    tariff = Tariff(**{
        "zev": factories.ZevFactory(), "name": "Supplement", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.FEED_IN, "valid_from": date(2027, 1, 1),
        "feed_in_role": FeedInRole.ADD_ON, **fields,
    })

    with pytest.raises(ValidationError) as error:
        tariff.full_clean()

    assert error.value.error_dict["feed_in_role"][0].code == "add_on_feed_in_only"


def test_premium_tariff_cannot_be_an_add_on(premium_tariff, admin_client):
    response = admin_client.patch(
        f"/api/v1/tariffs/tariffs/{premium_tariff.pk}/", {"feed_in_role": FeedInRole.ADD_ON}, format="json",
    )

    assert response.status_code == 400, response.data
    assert ("feed_in_role", "premium_add_on") in error_codes(response)


def test_base_feed_in_tariff_may_not_overlap_a_premium_tariff(premium_tariff, admin_client):
    payload = {
        "zev": str(premium_tariff.zev_id), "name": "Fixed feed-in", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.FEED_IN,
        "valid_from": "2026-07-01", "valid_to": "2027-01-01",
    }

    refused = admin_client.post("/api/v1/tariffs/tariffs/", payload, format="json")
    assert refused.status_code == 400, refused.data
    assert ("valid_from", "premium_base_overlap") in error_codes(refused)
    entry = next(e for e in refused.json()["validation_errors"] if e["code"] == "premium_base_overlap")
    assert entry["params"] == {"name": premium_tariff.name, "date": "2027-01-01"}

    # Ending the day before the premium starts leaves one base remuneration per day.
    accepted = admin_client.post("/api/v1/tariffs/tariffs/", {**payload, "valid_to": "2026-12-31"}, format="json")
    assert accepted.status_code == 201, accepted.data

    # Extending it back into the premium's validity is refused the same way.
    extended = admin_client.patch(
        f"/api/v1/tariffs/tariffs/{accepted.json()['id']}/", {"valid_to": None}, format="json",
    )
    assert extended.status_code == 400, extended.data
    assert ("valid_from", "premium_base_overlap") in error_codes(extended)


def test_premium_tariff_may_not_overlap_a_base_feed_in_tariff(sources):
    zev = factories.ZevFactory()
    static_feed_in(zev, "Fixed feed-in", valid_from=date(2026, 1, 1))

    with pytest.raises(ValidationError) as error:
        feed_in_tariff(*sources, zev=zev)

    refused = error.value.error_dict["valid_from"][0]
    assert refused.code == "premium_base_overlap"
    assert refused.params["name"] == "Fixed feed-in"
    assert not Tariff.objects.filter(zev=zev, feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM).exists()


def test_add_on_overlaps_a_premium_tariff_until_it_claims_the_base(premium_tariff, admin_client):
    hkn = static_feed_in(premium_tariff.zev, role=FeedInRole.ADD_ON)

    response = admin_client.patch(
        f"/api/v1/tariffs/tariffs/{hkn.pk}/", {"feed_in_role": FeedInRole.BASE}, format="json",
    )

    assert response.status_code == 400, response.data
    assert ("valid_from", "premium_base_overlap") in error_codes(response)
    hkn.refresh_from_db()
    assert hkn.feed_in_role == FeedInRole.ADD_ON


def test_feed_in_tariffs_still_stack_without_a_premium_tariff(sources):
    zev = factories.ZevFactory()
    static_feed_in(zev, "Fixed feed-in")
    static_feed_in(zev, "HKN")

    feed_in_tariff(*sources, premium=False, zev=zev)

    assert zev.tariffs.filter(feed_in_role=FeedInRole.BASE).count() == 3


@pytest.mark.parametrize("action", ["new-version", "duplicate"])
@pytest.mark.parametrize(("data", "role"), [
    pytest.param({}, FeedInRole.ADD_ON, id="copied"),
    pytest.param({"feed_in_role": FeedInRole.BASE}, FeedInRole.BASE, id="override"),
])
def test_tariff_copy_keeps_its_feed_in_role(admin_client, action, data, role):
    hkn = static_feed_in(factories.ZevFactory(), role=FeedInRole.ADD_ON)
    data = {"valid_from": "2027-04-01", **data, **({"name": "HKN 2"} if action == "duplicate" else {})}

    response = admin_client.post(f"/api/v1/tariffs/tariffs/{hkn.pk}/{action}/", data, format="json")

    assert response.status_code == 201, response.data
    assert response.json()["feed_in_role"] == role


def test_copied_add_on_beside_a_premium_tariff_stays_an_add_on(premium_tariff, admin_client):
    hkn = static_feed_in(premium_tariff.zev, role=FeedInRole.ADD_ON)
    url = f"/api/v1/tariffs/tariffs/{hkn.pk}/duplicate/"

    copied = admin_client.post(url, {"name": "HKN 2"}, format="json")
    claimed = admin_client.post(url, {"name": "HKN 3", "feed_in_role": FeedInRole.BASE}, format="json")

    assert copied.status_code == 201, copied.data
    assert claimed.status_code == 400, claimed.data
    assert ("valid_from", "premium_base_overlap") in error_codes(claimed)

