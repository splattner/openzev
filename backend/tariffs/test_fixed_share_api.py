from datetime import date
from decimal import Decimal
from importlib import import_module

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.exceptions import IrreversibleError

from tariffs.models import BillingMode, EnergyType, Tariff, TariffCategory
from testing import factories
from testing.openapi import validate_json_response

pytestmark = pytest.mark.django_db
ROOT = "/api/v1/tariffs/tariffs/"


def payload(zev):
    return {
        "zev": str(zev.pk), "name": "Local", "billing_mode": "fixed_share", "category": "energy",
        "energy_type": "local", "producer_share_percent": "50", "valid_from": "2026-01-01",
    }


def test_scope_and_versioned_parameters(zev, owner_client, participant_client):
    body = payload(zev)
    assert participant_client.post(ROOT, body, format="json").status_code in (400, 403)
    assert owner_client.post(ROOT, payload(factories.ZevFactory()), format="json").status_code == 400
    result = owner_client.post(ROOT, body, format="json")
    assert result.status_code == 201, result.data
    validate_json_response(result)
    assert result.data["include_feed_in_add_ons"] is False
    assert result.data["local_zero_floor"] is False
    assert result.data["grid_price_cap_percent"] is None
    assert result.data["fixed_share_summary"]["price_chf_per_kwh"] is None
    url = f"{ROOT}{result.data['id']}/"
    saved = owner_client.patch(url, {
        "local_zero_floor": True, "include_feed_in_add_ons": True, "grid_price_cap_percent": "80",
    }, format="json")
    assert saved.data["producer_share_percent"] == "50.00"
    version = owner_client.post(url + "new-version/", {
        "valid_from": "2026-07-01", "producer_share_percent": "0.00",
    }, format="json")
    assert version.status_code == 201, version.data
    assert version.data["include_feed_in_add_ons"] is True
    assert version.data["local_zero_floor"] is True
    assert version.data["grid_price_cap_percent"] == "80.00"
    assert version.data["producer_share_percent"] == "0.00"
    assert owner_client.get(url).data["valid_to"] == "2026-06-30"
    conflict = owner_client.post(url + "duplicate/", {"name": "Other", "valid_from": "2026-05-01"}, format="json")
    assert conflict.json()["validation_errors"][0]["params"]["date"] == "2026-05-01"
    duplicate = {"name": "Other", "valid_from": "2026-08-01", "include_feed_in_add_ons": False,
                 "grid_price_cap_percent": None}
    assert owner_client.post(url + "duplicate/", duplicate, format="json").status_code == 400
    Tariff.objects.filter(pk=version.data["id"]).update(valid_to=date(2026, 7, 31))
    copied = owner_client.post(url + "duplicate/", duplicate, format="json")
    assert copied.status_code == 201, copied.data
    assert copied.data["producer_share_percent"] == "50.00"
    assert copied.data["include_feed_in_add_ons"] is False
    assert copied.data["local_zero_floor"] is True
    assert copied.data["grid_price_cap_percent"] is None


@pytest.mark.parametrize("invalid", [
    {"energy_type": "grid"}, {"category": "levies"}, {"fixed_price_chf": "1"},
    {"producer_share_percent": None}, {"producer_share_percent": "-0.01"},
    {"producer_share_percent": "100.01"}, {"producer_share_percent": "0.001"},
    {"initial_percentage": "10"}, {"initial_periods": [{"period_type": "flat", "price_chf_per_kwh": ".1"}]},
    {"billing_mode": "energy", "producer_share_percent": None, "include_feed_in_add_ons": True},
    {"billing_mode": "energy", "producer_share_percent": None, "grid_price_cap_percent": "80"},
    {"grid_price_cap_percent": "0"}, {"grid_price_cap_percent": "100.01"},
    {"billing_mode": "energy"}, {"minimum_price_chf_per_kwh": "0.10"},
])
def test_incompatible_fields_are_rejected(zev, owner_client, invalid):
    response = owner_client.post(ROOT, {**payload(zev), **invalid}, format="json")
    assert response.status_code == 400, response.data
    assert not zev.tariffs.exists()


def test_both_write_directions_and_no_fee_or_export_reclassification(zev, owner_client):
    local = factories.flat_tariff(zev)
    response = owner_client.post(ROOT, payload(zev), format="json")
    assert response.status_code == 400
    assert response.json()["validation_errors"][0]["code"] == "fixed_share_local_overlap"
    local.delete()
    fixed = owner_client.post(ROOT, payload(zev), format="json")
    assert fixed.status_code == 201
    with pytest.raises(ValidationError):
        factories.percentage_tariff(zev, category=TariffCategory.ENERGY)
    factories.percentage_tariff(zev, category=TariffCategory.LEVIES)
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN)
    with pytest.raises(ValidationError):
        factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN)
    tariff = Tariff.objects.get(pk=fixed.data["id"])
    with pytest.raises(ValidationError):
        period = factories.TariffPeriodFactory.build(tariff=tariff, price_chf_per_kwh=Decimal(".10"))
        period.full_clean()
    url = f"{ROOT}{tariff.pk}/new-version/"
    response = owner_client.post(url, {
        "valid_from": "2026-04-01", "periods": [{"period_type": "flat", "price_chf_per_kwh": ".1"}],
    }, format="json")
    assert response.status_code == 400
    tariff.refresh_from_db()
    assert tariff.valid_to is None
    assert tariff.billing_mode == BillingMode.FIXED_SHARE


@pytest.mark.parametrize("field,day", [("valid_from", "0001-01-01"), ("valid_from", "9999-12-31"),
                                       ("valid_to", "9999-12-31")])
def test_calendar_limits_do_not_break_tariff_reads(zev, owner_client, field, day):
    factories.flat_tariff(zev, energy_type=EnergyType.GRID)
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN)
    response = owner_client.post(ROOT, {**payload(zev), field: day}, format="json")
    assert response.status_code == 201, response.data
    chart = f"progression/?zev_id={zev.pk}&energy_type=local"
    assert [owner_client.get(ROOT + path).status_code for path in ("", "series/", chart)] == [200] * 3


@pytest.mark.parametrize("start,end,overlap", [
    ("2026-04-01", "2026-05-31", None), ("2026-03-15", "2026-03-20", "2026-03-15"),
    ("2026-04-01", "2026-06-30", "2026-06-01"), ("2026-01-01", None, "2026-03-01"),
])
def test_feed_in_bases_may_overlap_only_outside_the_fixed_share(zev, owner_client, start, end, overlap):
    for valid_from, valid_to in [(None, None), (date(2026, 3, 1), date(2026, 3, 31)), (date(2026, 6, 1), None)]:
        factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, valid_from=valid_from, valid_to=valid_to)
    response = owner_client.post(ROOT, {**payload(zev), "valid_from": start, "valid_to": end}, format="json")
    if overlap is None:
        assert response.status_code == 201, response.data
    else:
        error = response.json()["validation_errors"][0]
        assert (error["code"], error["params"]["date"]) == ("fixed_share_feed_in_overlap", overlap)


def test_disjoint_corrections_preserve_current_values_and_guard_rollback(zev, owner_client, admin_client):
    migration = import_module("tariffs.migrations.0026_fixed_share_local")
    migration.require_no_fixed_shares(apps, connection.schema_editor())
    created = owner_client.post(ROOT, payload(zev), format="json")
    url = f"{ROOT}{created.data['id']}/"
    assert admin_client.patch(url, {"producer_share_percent": "25"}, format="json").status_code == 200
    result = owner_client.patch(url, {"local_zero_floor": True}, format="json")
    assert result.data["producer_share_percent"] == "25.00" and result.data["local_zero_floor"]
    with pytest.raises(IrreversibleError, match="fixed-share"):
        migration.require_no_fixed_shares(apps, connection.schema_editor())
    migration = import_module("tariffs.migrations.0027_local_price_cap")
    migration.require_no_price_caps(apps, connection.schema_editor())
    assert owner_client.patch(url, {"grid_price_cap_percent": "80"}, format="json").status_code == 200
    with pytest.raises(IrreversibleError, match="price cap"):
        migration.require_no_price_caps(apps, connection.schema_editor())
