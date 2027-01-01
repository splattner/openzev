"""Raw readings and the community and personal splits have different contracts."""

from datetime import date, timedelta

import pytest
from rest_framework.test import APIClient

from allocation.validity import period_start_dt
from analytics.testing import Community
from metering.models import MeterReading
from testing.helpers import authenticate

DAY = date(2026, 10, 25)  # 25 civil hours
START = period_start_dt(DAY)
BASE = "/api/v1/metering/readings/"


@pytest.fixture
def community(db):
    return Community()


def read(community, endpoint, *, personal=False, **params):
    client = APIClient()
    authenticate(client, community.alice_user if personal else community.manager)
    return client.get(f"{BASE}{endpoint}/", {
        "zev_id": str(community.zev.id), "date_from": DAY.isoformat(), "date_to": DAY.isoformat(), **params,
    })


def test_meter_output_includes_local_use_and_only_surplus_is_exported(community):
    community.reading(community.dan_mp, START, "4707.59", "out")
    community.reading(community.alice_mp, START, "1842.95")
    chart = read(community, "chart-data").json()
    assert chart[0]["out_kwh"] == 4707.59
    summary = read(community, "dashboard-summary", participant_id=str(community.dan.id)).json()
    assert summary["totals"]["produced_kwh"] == summary["zev_totals"]["produced_kwh"] == 4707.59
    assert summary["totals"]["exported_kwh"] == summary["zev_totals"]["exported_kwh"] == 2864.64
    personal = read(community, "dashboard-summary", personal=True).json()
    assert personal["zev_totals"] == summary["zev_totals"]
    assert personal["totals"]["consumed_from_zev_kwh"] == 1842.95


@pytest.mark.parametrize("personal", [True, False])
def test_dashboard_and_profile_accept_a_switch_at_swiss_midnight(community, personal):
    midnight = period_start_dt(DAY + timedelta(days=1))
    for ts, resolution in [(midnight - timedelta(hours=1), "hourly"), (midnight, "15min")]:
        MeterReading.objects.create(metering_point=community.alice_mp, timestamp=ts, resolution=resolution, energy_kwh=1)
        MeterReading.objects.create(
            metering_point=community.dan_mp, timestamp=ts, resolution=resolution, energy_kwh=2, direction="out",
        )
    params = {"personal": personal, "participant_id": str(community.alice.id), "date_to": "2026-10-26"}
    summary = read(community, "dashboard-summary", bucket="hour", **params).json()
    assert summary["zev_totals"]["exported_kwh"] == 2
    assert read(community, "hourly-profile", **params).json()["hourly_profile"] is not None


@pytest.mark.parametrize("personal", [True, False])
@pytest.mark.parametrize("resolution, energy, reason", [
    ("hourly", 4, "interval"), ("legacy", 4, "interval"), ("15min", -1, "negative"),
])
def test_filtered_dashboard_checks_unassigned_production(community, personal, resolution, energy, reason):
    community.reading(community.alice_mp, START, "1")
    orphan = community.zev.metering_points.create(meter_id="other-output", meter_type="production")
    MeterReading.objects.create(
        metering_point=orphan, timestamp=START, energy_kwh=energy, direction="out", resolution=resolution,
    )
    response = read(community, "dashboard-summary", personal=personal, participant_id=str(community.alice.pk))
    assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings")
    assert response.json()["params"]["reason"] == reason
    assert orphan.meter_id not in response.json()["detail"]


def test_raw_correction_remains_available(community):
    community.reading(community.dan_mp, START, "-1", "out")
    assert read(community, "chart-data").json()[0]["out_kwh"] == -1


@pytest.mark.parametrize("personal", [True, False])
def test_daily_readings_keep_their_civil_total_but_have_no_peak_hour(community, personal):
    MeterReading.objects.create(metering_point=community.alice_mp, timestamp=START, energy_kwh=25, resolution="daily")

    params = {"personal": personal, "participant_id": str(community.alice.pk)}
    assert read(community, "hourly-profile", **params).json()["hourly_profile"] is None
    hourly = read(community, "dashboard-summary", bucket="hour", **params)
    assert (hourly.status_code, hourly.json()["code"]) == (422, "insufficient_resolution")
    day = read(community, "dashboard-summary", **params).json()
    assert day["zev_totals"]["consumed_kwh"] == 25
    assert day["timeline"][0]["bucket"] == "2026-10-25T00:00:00+02:00"
    chart_params = {"personal": personal, "metering_point": str(community.alice_mp.pk)}
    chart = read(community, "chart-data", bucket="hour", **chart_params)
    assert (chart.status_code, chart.json()["code"]) == (422, "insufficient_resolution")
    assert read(community, "chart-data", **chart_params).json()[0]["in_kwh"] == 25


def test_daily_and_quarter_hour_consumption_do_not_form_a_midnight_peak(community):
    MeterReading.objects.create(metering_point=community.alice_mp, timestamp=START, energy_kwh=24, resolution="daily")
    community.reading(community.common_mp, START + timedelta(hours=12), "1")
    response = read(community, "hourly-profile", personal=True)
    assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings")
    assert read(community, "chart-data", bucket="hour").status_code == 422
    assert read(community, "chart-data").json()[0]["in_kwh"] == 25


@pytest.mark.parametrize("personal", [True, False])
def test_daily_readings_at_swiss_and_utc_midnight_have_different_starts(community, personal):
    for meter, direction, timestamp in (
        (community.alice_mp, "in", START),
        (community.dan_mp, "out", START + timedelta(hours=2)),
    ):
        MeterReading.objects.create(
            metering_point=meter, timestamp=timestamp, resolution="daily", direction=direction, energy_kwh=5,
        )
    response = read(community, "dashboard-summary", personal=personal)
    assert (response.status_code, response.json()["params"]["reason"]) == (422, "interval")
    assert read(community, "chart-data").json()[0]["out_kwh"] == 5


def test_raw_hourly_chart_identifies_unsupported_intervals(community):
    MeterReading.objects.create(metering_point=community.alice_mp, timestamp=START, resolution="legacy", energy_kwh=1)
    response = read(community, "chart-data", bucket="hour")
    assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings")
    assert read(community, "chart-data").json()[0]["in_kwh"] == 1
