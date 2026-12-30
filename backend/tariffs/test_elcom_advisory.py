"""Dated price examples stay separate from issuance and billing."""

from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from accounts.models import VatRate
from invoices.models import ContractIssue
from invoices.test_dynamic_pricing import dynamic_tariff, make_source, store
from invoices.test_engine_pricing import _ht_nt_tariff
from tariffs.advisory import advisory
from tariffs.models import BillingMode
from tariffs.reference.profiles import Profile
from testing import factories
from testing.helpers import authenticate, clear_vat_rates
from testing.openapi import validate_json_response
from zev.models import VatMode, ZevAccessGrant, ZevAccessRole

pytestmark = pytest.mark.django_db
URL = "/api/v1/tariffs/elcom-advisory/"
DAY = date(2027, 2, 1)


@pytest.fixture
def site(zev):
    clear_vat_rates()
    VatRate.objects.create(rate=Decimal("0.081"), valid_from=date(2026, 1, 1))
    zev.postal_code = "3110"
    zev.grid_operator_elcom_id = 625
    zev.save()
    return zev


def h4(result):
    return next(row for row in result["profiles"] if row["code"] == "H4")


def get(client, site, **params):
    return client.get(URL, {"zev_id": str(site.pk), "as_of": DAY.isoformat(), **params})


@pytest.mark.parametrize("disabled", [False, True])
def test_read_scope_and_snapshot(site, owner_client, admin_client, participant_client, participant_user, disabled):
    viewer = factories.UserFactory()
    ZevAccessGrant.objects.create(zev=site, user=viewer, role=ZevAccessRole.VIEWER)
    viewer_client = APIClient()
    authenticate(viewer_client, viewer)
    participant = factories.ParticipantFactory(zev=site, user=participant_user)
    issue = ContractIssue.objects.create(
        participant=participant, version=1, document_number="Existing", language="de", context_hash="abc", pdf=b"old",
    )
    if disabled:
        site.disabled_at = django_timezone.now()
        site.save()
    factories.flat_tariff(site, energy_type="grid", price="0.25")
    factories.percentage_tariff(site, category="energy", percentage="80")
    with patch("urllib.request.urlopen", side_effect=AssertionError("offline only")):
        for client in (owner_client, admin_client, viewer_client):
            response = get(client, site)
            assert response.status_code == 200
            validate_json_response(response)
            data = response.json()
            assert data["status"] == "ready" and data["municipality_id"] == 616
            assert data["operator_id"] == 625 and "IWM" in data["operator_name"]
            assert h4(data)["variable_net_rp"] == "26.750333333"
            assert str(participant.pk) not in str(data) and participant.email not in str(data)
    assert get(APIClient(), site).status_code == 401
    assert get(participant_client, site).status_code == 403
    outside = factories.ZevFactory()
    for client in (viewer_client, owner_client):
        response = get(client, outside)
        assert response.status_code == 404
        validate_json_response(response)
    assert owner_client.get(URL).status_code == 400
    assert get(owner_client, site, as_of="invalid").status_code == 400
    assert owner_client.post(URL, {"zev_id": str(site.pk)}).status_code == 405
    issue.refresh_from_db()
    assert bytes(issue.pdf) == b"old" and ContractIssue.objects.count() == 1


@pytest.mark.parametrize("operator,postcode,year", [
    (None, "3110", 2027), (625, "8001", 2027), (113, "4303", 2027), (625, "3110", 2028),
])
def test_no_fallback(site, operator, postcode, year):
    site.postal_code, site.grid_operator_elcom_id = postcode, operator
    data = advisory(site, DAY.replace(year=year))
    assert data["status"] == "unavailable" and not data["profiles"] and data["prices"] is None


@pytest.mark.parametrize("mode,local,grid", [
    (VatMode.NOT_REGISTERED, "22", "25"),
    (VatMode.INCLUSIVE, "23.62", "27.025"),
    (VatMode.REGISTERED, "23.782", "27.025"),
])
def test_percentage_and_additional_local_line_use_dated_vat(site, mode, local, grid):
    site.vat_mode = mode
    factories.flat_tariff(site, energy_type="grid", price="0.20")
    factories.flat_tariff(site, energy_type="grid", category="levies", price="0.05")
    factories.percentage_tariff(site, energy_type="grid", percentage="30")
    first = factories.flat_tariff(site, price="0.02")
    extra = factories.percentage_tariff(site, category="energy", percentage="80")
    data = advisory(site, DAY)
    prices = data["prices"]
    assert prices["local_names"] == sorted([first.name, extra.name])
    assert prices["grid_base_rp"] == 25 and prices["grid_rp"] == Decimal(grid)
    assert prices["local_base_rp"] == 22 and len(prices["grid_names"]) == 2
    assert prices["local_rp"] == Decimal(local)
    assert h4(data)["total_rp"] == Decimal("33.096977")
    assert h4(data)["review"] is None
    assert {p["code"] for p in data["profiles"] if p["annual_kwh"] == 4500} == {"H3", "H4"}


@pytest.mark.parametrize("price,review", [
    ("0.24494", None), ("0.24495", "example"), ("0.30617", "example"), ("0.30618", "total"),
])
def test_review_at_display_precision_and_neutral_fixed_fee_gap(site, price, review):
    clear_vat_rates()
    VatRate.objects.create(rate=Decimal("0"), valid_from=date(2027, 1, 1))
    factories.flat_tariff(site, energy_type="grid", price="0.26750")
    factories.flat_tariff(site, price=price)
    row = h4(advisory(site, DAY))
    assert row["review"] == review
    assert row["grid_difference_rp"] == 0
    assert row["example_rp"] == Decimal("24.4936")


@pytest.mark.parametrize("cap,local", [(None, 25), (Decimal("80"), 16)])
def test_fixed_share_cap_is_a_setting(site, cap, local):
    factories.flat_tariff(site, energy_type="grid", price="0.20")
    factories.flat_tariff(site, energy_type="feed_in", price="0.30")
    factories.TariffFactory(zev=site, billing_mode=BillingMode.FIXED_SHARE, producer_share_percent=50,
                             grid_price_cap_percent=cap)
    prices = advisory(site, DAY)["prices"]
    assert prices["fixed_share"] and prices["cap_percent"] == cap and prices["local_rp"] == local


def test_vat_missing_or_changed_and_partial_year(site):
    factories.flat_tariff(site, energy_type="grid")
    factories.flat_tariff(site, valid_from=DAY)
    data = advisory(site, DAY)
    assert data["status"] == "changing" and h4(data)["local_percent"] is None
    clear_vat_rates()
    data = advisory(site, DAY)
    assert data["status"] == "vat" and h4(data)["total_rp"] is None
    assert data["prices"]["local_rp"] is None
    VatRate.objects.create(rate=Decimal("0.075"), valid_from=DAY)
    assert advisory(site, DAY)["vat_percent"] == Decimal("7.5")


@pytest.mark.parametrize("local,grid", [("0", "0.2"), ("-0.1", "0.2"), ("0.2", "0"), ("0.2", "-0.1")])
def test_no_ratio_for_nonpositive_rates(site, local, grid):
    factories.flat_tariff(site, energy_type="grid", price=grid)
    factories.flat_tariff(site, price=local)
    data = advisory(site, DAY)
    assert data["status"] == "nonpositive"
    assert h4(data)["review"] is None and h4(data)["local_percent"] is None


@pytest.mark.parametrize("side", ["local", "grid"])
def test_metering_and_fee_only_prices_need_individual_review(site, side):
    factories.flat_tariff(site, energy_type="grid" if side == "local" else "local")
    factories.flat_tariff(site, energy_type=side, category="metering", price="0.01")
    assert advisory(site, DAY)["status"] == "missing"
    factories.flat_tariff(site, energy_type=side)
    result = advisory(site, DAY)
    assert result["status"] == "metering"
    assert h4(result)["local_percent"] is None and h4(result)["grid_difference_rp"] is None


def test_variable_outlier_below_flat_rate_example(site):
    factories.flat_tariff(site, energy_type="grid")
    factories.flat_tariff(site, price="0.25")
    # Higher fixed charges can push the variable price below the 80% example.
    profile = Profile(616, Decimal("30"), Decimal("2"), Decimal("270"), 4500)
    with patch("tariffs.advisory.standard_profiles", return_value={"H4": profile}):
        row = h4(advisory(site, DAY))
    assert row["variable_rp"] < 25 < row["example_rp"] and row["review"] == "variable"


def test_dated_vat_change_and_conflict(site):
    factories.flat_tariff(site, energy_type="grid")
    factories.flat_tariff(site)
    VatRate.objects.update(valid_to=date(2027, 1, 31))
    VatRate.objects.create(rate=Decimal("0.075"), valid_from=DAY)
    result = advisory(site, DAY)
    assert result["status"] == "changing" and result["vat_percent"] == Decimal("7.5")
    assert h4(result)["local_percent"] is None
    VatRate.objects.update(valid_to=None)
    assert advisory(site, DAY)["status"] == "vat"


def test_time_bands_and_incomplete_dynamic_inputs(site):
    _ht_nt_tariff(site)
    factories.percentage_tariff(site, category="energy", percentage="80")
    data = advisory(site, DAY)
    assert data["status"] == "varying" and h4(data)["local_percent"] is None
    assert data["prices"]["local_base_rp"] is None
    assert (data["prices"]["local_rp"], data["prices"]["local_high_rp"]) == (8, 24)
    source = make_source()
    dynamic_tariff(site, source)
    store(source, datetime(2027, 1, 31, 23, tzinfo=timezone.utc), "0.1", minutes=720)
    missing = advisory(site, DAY)
    assert missing["status"] == "missing" and missing["prices"]["local_rp"] is None
    store(source, datetime(2027, 2, 1, 11, tzinfo=timezone.utc), "0.2", minutes=720)
    complete = advisory(site, DAY)
    assert complete["status"] == "varying" and complete["prices"]["grid_base_rp"] is None
    assert complete["prices"]["local_high_rp"] == 40 and h4(complete)["review"] is None


@pytest.mark.parametrize("grid,status", [
    ("none", "missing"), ("bands", "varying"), ("zero", "nonpositive"), ("meter", "metering"),
    ("moving", "changing"),
])
def test_independent_flat_local_price_can_warn_without_annual_grid_comparison(site, grid, status):
    factories.flat_tariff(site, price="0.40")
    if grid == "bands":
        _ht_nt_tariff(site)
    elif grid != "none":
        factories.flat_tariff(site, energy_type="grid", valid_from=DAY if grid == "moving" else None)
        if grid in {"zero", "meter"}:
            factories.flat_tariff(site, energy_type="grid", category="metering" if grid == "meter" else "levies",
                                  price="0.01" if grid == "meter" else "0")
    result = advisory(site, DAY)
    assert result["status"] == status and result["prices"]["local_reviewable"]
    assert h4(result)["review"] == "total"
    assert h4(result)["local_percent"] is None and h4(result)["grid_difference_rp"] is None


def test_midyear_review_uses_only_the_selected_day(site):
    factories.flat_tariff(site, energy_type="grid", price="0.35")
    factories.percentage_tariff(site, category="energy", percentage="100", valid_from=date(2027, 7, 1))
    assert h4(advisory(site, DAY))["review"] is None
    result = advisory(site, date(2027, 7, 1))
    assert result["status"] == "changing" and result["prices"]["local_reviewable"]
    assert h4(result)["review"] == "total" and h4(result)["local_percent"] is None
    factories.flat_tariff(site, category="metering", price="0.02")
    assert h4(advisory(site, date(2027, 7, 1)))["review"] is None


def test_bandless_line_remains_diagnostic_only(site):
    factories.TariffFactory(zev=site, name="A")
    priced = factories.flat_tariff(site, price="0.40")
    factories.flat_tariff(site, energy_type="grid")
    result = advisory(site, DAY)
    assert result["prices"]["local_names"] == ["A", priced.name]
    assert not result["prices"]["local_reviewable"] and h4(result)["review"] is None


def test_repeated_autumn_hour_is_required_for_grid_dependent_price(site):
    source = make_source()
    dynamic_tariff(site, source)
    factories.flat_tariff(site, energy_type="grid", price="0.20")
    factories.percentage_tariff(site, category="energy", percentage="100")
    day = date(2027, 10, 31)
    store(source, datetime(2027, 10, 30, 22, tzinfo=timezone.utc), "0.20", minutes=180)
    store(source, datetime(2027, 10, 31, 2, tzinfo=timezone.utc), "0.20", minutes=1260)
    assert advisory(site, day)["status"] == "missing"
    store(source, datetime(2027, 10, 31, 1, tzinfo=timezone.utc), "0.30", minutes=60)
    result = advisory(site, day)
    assert result["status"] == "varying" and result["prices"]["local_high_rp"] == 50
    assert not result["prices"]["local_reviewable"] and h4(result)["review"] is None
