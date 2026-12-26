"""Configuring a statutory premium feed-in tariff through the tariff API.

Billing itself is covered in ``invoices/test_dynamic_pricing.py``; these only
need sources and a tariff, no readings.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from audit.models import AuditEvent
from invoices.models import InvoiceDynamicSourceEvidence
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, FeedInPricingMode, FeedInRole, Tariff, TariffCategory
from testing import factories
from testing.feed_in import feed_in_tariff, make_premium_sources, make_source, reference_source, static_feed_in
from testing.openapi import validate_json_response
from zev.models import ZevAccessGrant, ZevAccessRole

pytestmark = pytest.mark.django_db

MONTHLY_URL = "https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv"


@pytest.fixture
def sources():
    return make_premium_sources()


def test_tariff_cannot_move_outside_the_managed_communities(zev, owner_client):
    tariff = static_feed_in(zev)
    response = owner_client.patch(
        f"/api/v1/tariffs/tariffs/{tariff.pk}/", {"zev": str(factories.ZevFactory().pk)}, format="json",
    )
    assert response.status_code == 400, response.data
    assert "zev" in response.data
    tariff.refresh_from_db()
    assert tariff.zev == zev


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


@pytest.mark.parametrize("endpoint", ["", "discover/"])
def test_manual_market_price_setup_stays_unavailable(admin_client, endpoint):
    response = admin_client.post(f"/api/v1/tariffs/dynamic-sources/{endpoint}", {
        "label": "Unsupported source", "url": "https://example.invalid/",
        "api_version": DynamicApiVersion.BFE_MARKET_PRICE, "tariff_type": EnergyType.FEED_IN,
    }, format="json")

    assert response.status_code == 400, response.data
    assert ("api_version", "bfe_market_price_unavailable") in error_codes(response)
    assert not DynamicTariffSource.objects.filter(api_version=DynamicApiVersion.BFE_MARKET_PRICE).exists()


def test_premium_fields_are_written_through_the_tariff_api(sources, admin_client):
    market, reference = sources
    created = admin_client.post("/api/v1/tariffs/tariffs/", {
        "zev": str(factories.ZevFactory().pk), "name": "Statutory feed-in",
        "category": TariffCategory.ENERGY, "billing_mode": BillingMode.ENERGY,
        "energy_type": EnergyType.FEED_IN, "valid_from": "2027-01-01",
        "dynamic_source": str(market.pk), "feed_in_pricing_mode": FeedInPricingMode.STATUTORY_PREMIUM,
        "rmp_source": str(reference.pk), "minimum_price_chf_per_kwh": "0.06000",
        "feed_in_settlement_confirmed": True,
    }, format="json")

    assert created.status_code == 201, created.data
    validate_json_response(created)
    body = created.json()
    assert body["feed_in_settlement_confirmed"] is True
    assert (body["feed_in_pricing_mode"], body["rmp_source"], body["minimum_price_chf_per_kwh"]) == (
        FeedInPricingMode.STATUTORY_PREMIUM, str(reference.pk), "0.06000",
    )

    # The reference series is the plant's technology setting; until a premium
    # is billed, correcting it is an ordinary edit.
    hydro = reference_source("wasserkraft")
    url = f"/api/v1/tariffs/tariffs/{body['id']}/"
    change = {"rmp_source": str(hydro.pk), "feed_in_settlement_confirmed": True}
    incomplete = admin_client.patch(url, change, format="json")
    assert incomplete.status_code == 400, incomplete.data
    assert ("minimum_price_chf_per_kwh", "premium_minimum_required") in error_codes(incomplete)
    updated = admin_client.patch(url, {**change, "minimum_price_chf_per_kwh": "0.12000"}, format="json")
    assert updated.status_code == 200, updated.data
    assert updated.json()["rmp_source"] == str(hydro.pk)


def test_reference_usage_combines_floor_and_premium_versions_without_counting_a_zev_twice(
    sources, admin_client, zev,
):
    market, reference = sources
    feed_in_tariff(*sources, zev=zev, premium=False, valid_from=date(2026, 1, 1), valid_to=date(2026, 12, 31))
    feed_in_tariff(*sources, zev=zev)
    feed_in_tariff(*sources)

    response = admin_client.get("/api/v1/tariffs/dynamic-sources/")

    assert response.status_code == 200
    counts = {
        row["id"]: (row["linked_tariff_count"], row["linked_zev_count"])
        for row in response.json()["results"]
    }
    assert counts[str(reference.pk)] == (3, 2)
    assert counts[str(market.pk)] == (2, 2)


def test_reference_history_requires_access_to_a_linked_zev(premium_tariff, owner_client, owner_user, zev):
    # The account manages another ZEV, so it can list sources but cannot
    # see this one's prices until it can view the tariff using it.
    url = f"/api/v1/tariffs/dynamic-sources/{premium_tariff.rmp_source_id}/prices/"
    assert owner_client.get(url).status_code == 403
    ZevAccessGrant.objects.create(zev=premium_tariff.zev, user=owner_user, role=ZevAccessRole.VIEWER)

    response = owner_client.get(url)

    assert response.status_code == 200, response.data
    assert response.json()["source"] == str(premium_tariff.rmp_source_id)


def test_a_reference_used_only_by_a_premium_is_reported_in_use_on_delete(premium_tariff, admin_client):
    reference = premium_tariff.rmp_source
    response = admin_client.delete(
        f"/api/v1/tariffs/dynamic-sources/{reference.pk}/", {"confirmation": reference.label},
    )

    assert response.status_code == 409
    error = response.json()["validation_errors"][0]
    assert error["code"] == "source_in_use"
    assert error["params"] == {"tariff_count": 1, "community_count": 1}
    assert DynamicTariffSource.objects.filter(pk=reference.pk).exists()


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

    if premium:
        data = {**data, "feed_in_settlement_confirmed": True}
    response = admin_client.post(f"/api/v1/tariffs/tariffs/{tariff.pk}/{action}/", data, format="json")

    assert response.status_code == 201, response.data
    body = response.json()
    assert (body["feed_in_pricing_mode"], body["rmp_source"], body["minimum_price_chf_per_kwh"]) == (
        tariff.feed_in_pricing_mode, str(tariff.rmp_source_id) if premium else None, minimum,
    )


@pytest.mark.parametrize("action", ["new-version", "duplicate"])
@pytest.mark.parametrize("banded", [False, True])
def test_switch_to_premium_on_a_copy_keeps_the_predecessor_prices(sources, admin_client, action, banded):
    market, reference = sources
    end = date(2027, 3, 31) if action == "duplicate" else None
    if banded:
        original = static_feed_in(factories.ZevFactory(), name="Export", valid_to=end)
        factories.TariffPeriodFactory(tariff=original)
    else:
        original = feed_in_tariff(*sources, premium=False, valid_to=end)

    payload = {
        "name": "Another export tariff", "valid_from": "2027-04-01",
        "feed_in_pricing_mode": "statutory_premium", "minimum_price_chf_per_kwh": "0.06000",
        "rmp_source": str(reference.pk), "dynamic_source": str(market.pk), "feed_in_settlement_confirmed": True,
    }
    url = f"/api/v1/tariffs/tariffs/{original.pk}/{action}/"
    incomplete = {key: value for key, value in payload.items() if key != "minimum_price_chf_per_kwh"}
    refused = admin_client.post(url, incomplete, format="json")
    assert refused.status_code == 400, refused.data
    assert ("minimum_price_chf_per_kwh", "premium_minimum_required") in error_codes(refused)
    invalid = admin_client.post(url, {**payload, "dynamic_source": str(reference.pk)}, format="json")
    assert invalid.status_code == 400, invalid.data
    assert ("dynamic_source", "premium_market_source") in error_codes(invalid)
    original.refresh_from_db()
    assert original.valid_to == end

    response = admin_client.post(url, payload, format="json")
    assert response.status_code == 201, response.data
    premium = Tariff.objects.get(pk=response.data["id"])
    assert (premium.dynamic_source, premium.rmp_source) == (market, reference)
    assert not premium.periods.exists()
    original.refresh_from_db()
    assert original.valid_to == date(2027, 3, 31)
    assert original.feed_in_pricing_mode == FeedInPricingMode.FLOOR
    assert original.dynamic_source == (None if banded else reference)
    assert original.periods.exists() == banded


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
    pytest.param({"billing_mode": BillingMode.PERCENTAGE_OF_ENERGY}, id="percentage-of-grid"),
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


@pytest.mark.parametrize("billing_mode", [BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY])
def test_base_feed_in_tariff_may_not_overlap_a_premium_tariff(premium_tariff, admin_client, billing_mode):
    payload = {
        "zev": str(premium_tariff.zev_id), "name": "Fixed feed-in", "category": TariffCategory.ENERGY,
        "billing_mode": billing_mode, "energy_type": EnergyType.FEED_IN,
        "valid_from": "2026-07-01", "valid_to": "2027-01-01",
    }
    if billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
        payload["initial_percentage"] = "50"

    refused = admin_client.post("/api/v1/tariffs/tariffs/", payload, format="json")
    assert refused.status_code == 400, refused.data
    assert ("valid_from", "premium_base_overlap") in error_codes(refused)
    entry = next(e for e in refused.json()["validation_errors"] if e["code"] == "premium_base_overlap")
    assert entry["params"] == {"name": premium_tariff.name, "date": "2027-01-01"}
    assert ("as an add-on" in entry["message"]) == (billing_mode == BillingMode.ENERGY)

    # Ending the day before the premium starts leaves one base remuneration per day.
    accepted = admin_client.post("/api/v1/tariffs/tariffs/", {**payload, "valid_to": "2026-12-31"}, format="json")
    assert accepted.status_code == 201, accepted.data

    # Extending it back into the premium's validity is refused the same way.
    extended = admin_client.patch(
        f"/api/v1/tariffs/tariffs/{accepted.json()['id']}/", {"valid_to": None}, format="json",
    )
    assert extended.status_code == 400, extended.data
    assert ("valid_from", "premium_base_overlap") in error_codes(extended)


@pytest.mark.parametrize("billing_mode", [BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY])
def test_premium_tariff_may_not_overlap_a_base_feed_in_tariff(sources, billing_mode):
    zev = factories.ZevFactory()
    Tariff.objects.create(
        zev=zev, name="Fixed feed-in", valid_from=date(2026, 1, 1),
        billing_mode=billing_mode, energy_type=EnergyType.FEED_IN, category=TariffCategory.ENERGY,
    )

    with pytest.raises(ValidationError) as error:
        feed_in_tariff(*sources, zev=zev)

    refused = error.value.error_dict["valid_from"][0]
    assert refused.code == "premium_base_overlap"
    assert refused.params["name"] == "Fixed feed-in"
    assert ("as an add-on" in refused.messages[0]) == (billing_mode == BillingMode.ENERGY)
    assert not Tariff.objects.filter(zev=zev, feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM).exists()


def test_second_premium_cannot_be_suggested_as_an_add_on(premium_tariff, sources):
    with pytest.raises(ValidationError) as error:
        feed_in_tariff(*sources, name="Another premium", zev=premium_tariff.zev)
    refused = error.value.error_dict["valid_from"][0]
    assert refused.code == "premium_base_overlap"
    assert "add-on" not in refused.messages[0]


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


def test_premium_create_requires_an_explicit_community_settlement(sources, admin_client):
    market, reference = sources
    response = admin_client.post("/api/v1/tariffs/tariffs/", {
        "zev": str(factories.ZevFactory().pk), "name": "Direct DSO payments",
        "category": TariffCategory.ENERGY, "billing_mode": BillingMode.ENERGY,
        "energy_type": EnergyType.FEED_IN, "valid_from": "2027-01-01",
        "dynamic_source": str(market.pk), "feed_in_pricing_mode": FeedInPricingMode.STATUTORY_PREMIUM,
        "rmp_source": str(reference.pk), "minimum_price_chf_per_kwh": "0.06000",
    }, format="json")

    assert response.status_code == 400, response.data
    assert ("feed_in_settlement_confirmed", "premium_settlement_required") in error_codes(response)


@pytest.mark.parametrize("action", ["new-version", "duplicate", "edit"])
def test_premium_writes_must_reconfirm_settlement(premium_tariff, admin_client, action):
    url = f"/api/v1/tariffs/tariffs/{premium_tariff.pk}/"
    if action == "edit":
        response = admin_client.patch(url, {"minimum_price_chf_per_kwh": "0.03000"}, format="json")
    else:
        data = {"valid_from": "2027-04-01"}
        if action == "duplicate":
            data["name"] = "Other"
        response = admin_client.post(f"{url}{action}/", data, format="json")
    assert response.status_code == 400, response.data
    assert ("feed_in_settlement_confirmed", "premium_settlement_required") in error_codes(response)
    premium_tariff.refresh_from_db()
    assert premium_tariff.valid_to is None
    assert premium_tariff.minimum_price_chf_per_kwh == Decimal("0.06000")


@pytest.fixture
def unconfirmed_predecessor(premium_tariff):
    # Migration 0024 left existing premium tariffs without a declaration.
    Tariff.objects.filter(pk=premium_tariff.pk).update(
        feed_in_settlement_confirmed=False,
        updated_at=premium_tariff.updated_at - timedelta(days=1),
    )
    premium_tariff.refresh_from_db()
    return premium_tariff


def test_confirmed_new_version_closes_an_unconfirmed_premium(unconfirmed_predecessor, admin_client):
    updated_at = unconfirmed_predecessor.updated_at
    response = admin_client.post(
        f"/api/v1/tariffs/tariffs/{unconfirmed_predecessor.pk}/new-version/",
        {"valid_from": "2027-04-01", "feed_in_settlement_confirmed": True}, format="json",
    )

    assert response.status_code == 201, response.data
    successor = Tariff.objects.get(pk=response.data["id"])
    assert successor.valid_from == date(2027, 4, 1)
    assert successor.feed_in_settlement_confirmed is True
    unconfirmed_predecessor.refresh_from_db()
    assert unconfirmed_predecessor.valid_to == date(2027, 3, 31)
    assert unconfirmed_predecessor.feed_in_settlement_confirmed is False
    assert unconfirmed_predecessor.updated_at > updated_at
    event = AuditEvent.objects.get(action_type="tariff.new_version", target_id=str(successor.pk))
    assert event.metadata_json["closed_previous_on"] == "2027-03-31"


@pytest.mark.parametrize(("data", "error"), [
    pytest.param(
        {"feed_in_settlement_confirmed": False},
        ("feed_in_settlement_confirmed", "premium_settlement_required"), id="unconfirmed",
    ),
    pytest.param(
        {"feed_in_settlement_confirmed": True, "minimum_price_chf_per_kwh": None},
        ("minimum_price_chf_per_kwh", "premium_minimum_required"), id="invalid-minimum",
    ),
])
def test_rejected_new_version_leaves_unconfirmed_premium_open(unconfirmed_predecessor, admin_client, data, error):
    updated_at = unconfirmed_predecessor.updated_at
    response = admin_client.post(
        f"/api/v1/tariffs/tariffs/{unconfirmed_predecessor.pk}/new-version/",
        {"valid_from": "2027-04-01", **data}, format="json",
    )

    assert response.status_code == 400, response.data
    assert error_codes(response) == {error}
    unconfirmed_predecessor.refresh_from_db()
    assert unconfirmed_predecessor.valid_to is None
    assert unconfirmed_predecessor.feed_in_settlement_confirmed is False
    assert unconfirmed_predecessor.updated_at == updated_at
    assert unconfirmed_predecessor.zev.tariffs.filter(name=unconfirmed_predecessor.name).count() == 1


def test_leaving_premium_mode_discards_the_confirmation(premium_tariff, admin_client):
    url = f"/api/v1/tariffs/tariffs/{premium_tariff.pk}/"
    response = admin_client.patch(url, {"feed_in_pricing_mode": "floor", "rmp_source": None}, format="json")
    assert response.status_code == 200, response.data
    assert response.json()["feed_in_settlement_confirmed"] is False


def test_disabled_market_source_cannot_be_linked_on_create_or_update(sources, admin_client, zev):
    market, reference = sources
    DynamicTariffSource.objects.filter(pk=market.pk).update(enabled=False)
    pricing = {
        "dynamic_source": str(market.pk), "feed_in_pricing_mode": "statutory_premium",
        "rmp_source": str(reference.pk), "minimum_price_chf_per_kwh": "0.06000",
        "feed_in_settlement_confirmed": True,
    }
    url = "/api/v1/tariffs/tariffs/"
    created = admin_client.post(url, {
        "zev": str(zev.pk), "name": "Export", "billing_mode": "energy", "energy_type": "feed_in",
        "valid_from": "2027-01-01", **pricing,
    }, format="json")
    assert created.status_code == 400, created.data
    assert ("dynamic_source", "market_source_disabled") in error_codes(created)

    tariff = static_feed_in(zev)
    updated = admin_client.patch(f"{url}{tariff.pk}/", pricing, format="json")
    assert updated.status_code == 400, updated.data
    assert ("dynamic_source", "market_source_disabled") in error_codes(updated)
    tariff.refresh_from_db()
    assert tariff.dynamic_source_id is None


def test_correction_can_keep_a_disabled_market_source(premium_tariff, admin_client):
    market_id = premium_tariff.dynamic_source_id
    DynamicTariffSource.objects.filter(pk=market_id).update(enabled=False)
    response = admin_client.patch(f"/api/v1/tariffs/tariffs/{premium_tariff.pk}/", {
        "dynamic_source": str(market_id), "notes": "Correction", "feed_in_settlement_confirmed": True,
    }, format="json")
    assert response.status_code == 200, response.data
    assert response.json()["dynamic_source"] == str(market_id)


@pytest.mark.parametrize("action", ["new-version", "duplicate"])
@pytest.mark.parametrize("premium", [True, False])
def test_disabled_market_source_cannot_be_inherited_on_a_copy(sources, admin_client, action, premium):
    end = date(2027, 3, 31) if action == "duplicate" else None
    original = feed_in_tariff(*sources, valid_to=end, premium=premium, dynamic_source=sources[0])
    DynamicTariffSource.objects.filter(pk=original.dynamic_source_id).update(enabled=False)
    response = admin_client.post(f"/api/v1/tariffs/tariffs/{original.pk}/{action}/", {
        "valid_from": "2027-04-01", "name": "Another export", "feed_in_settlement_confirmed": True,
    }, format="json")
    assert response.status_code == 400, response.data
    assert ("dynamic_source", "market_source_disabled") in error_codes(response)
    original.refresh_from_db()
    assert original.valid_to == end


@pytest.mark.parametrize("action", ["new-version", "duplicate"])
def test_floor_copy_rejects_a_different_price_source(sources, admin_client, action):
    market, reference = sources
    original = feed_in_tariff(*sources, premium=False)
    response = admin_client.post(f"/api/v1/tariffs/tariffs/{original.pk}/{action}/", {
        "valid_from": "2027-04-01", "name": "Another export", "dynamic_source": str(market.pk),
    }, format="json")
    assert response.status_code == 400, response.data
    assert ("dynamic_source", "floor_source_inherited") in error_codes(response)
    original.refresh_from_db()
    assert original.valid_to is None
    assert original.dynamic_source_id == reference.pk
