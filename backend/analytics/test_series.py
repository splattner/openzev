"""The series itself: numbers, bucketing, grouping and limits (not who may see them)."""

from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest import mock

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from allocation.split import split_consumption
from analytics.dataset import bucket_start
from analytics.testing import DAY, NOON_1, Community
from metering.models import ReadingDirection, ReadingResolution
from testing.factories import AdminFactory
from testing.helpers import authenticate

URL = "/api/v1/analytics/series/"


@pytest.fixture
def community(db):
    return Community()


@pytest.fixture
def admin_client(db):
    client = APIClient()
    authenticate(client, AdminFactory())
    return client


def get(client, community, **params):
    query = {"zev": str(community.zev.pk), "from": DAY.isoformat(), "to": DAY.isoformat(), **params}
    return client.get(URL, query)


def rows_by(response, *keys):
    return {tuple(row[key] for key in keys): row for row in response.json()["results"]}


def test_zev_totals_split_into_local_grid_and_feed_in(admin_client, community):
    body = get(admin_client, community, group_by="zev", granularity="day").json()

    consumption = next(r for r in body["results"] if r["direction"] == "in")
    production = next(r for r in body["results"] if r["direction"] == "out")
    # Two intervals: 10 kWh consumed and 6 produced in each.
    assert (consumption["total_kwh"], consumption["local_kwh"], consumption["grid_kwh"]) == (20.0, 12.0, 8.0)
    assert (production["total_kwh"], production["local_kwh"], production["feed_in_kwh"]) == (12.0, 12.0, 0.0)
    assert consumption["feed_in_kwh"] is None and production["grid_kwh"] is None
    assert consumption["source"] == "metering"
    assert "hourly_load_coverage" not in consumption
    assert body["meta"]["scope"] == "zev" and body["meta"]["timezone"] == "Europe/Zurich"


def test_participant_rows_share_the_community_meter_by_weight(admin_client, community):
    response = get(admin_client, community, group_by="participant", direction="in")

    rows = rows_by(response, "participant")
    # Alice: 2 x (4 + 3/4); the pool gives every kWh a 60 % local share.
    assert rows[("Alice Muster",)]["total_kwh"] == 9.5
    assert rows[("Alice Muster",)]["local_kwh"] == pytest.approx(9.5 * 0.6, abs=0.001)
    assert rows[("Bob Beispiel",)]["total_kwh"] == 7.5
    assert rows[("Carol Common",)]["total_kwh"] == 1.5
    assert rows[("Dan Producer",)]["total_kwh"] == 1.5
    assert sum(r["total_kwh"] for r in rows.values()) == 20.0


def test_participant_grouping_matches_the_dashboard(admin_client, community):
    series = rows_by(get(admin_client, community, group_by="participant", direction="in"), "participant_id")
    dashboard = admin_client.get(
        "/api/v1/metering/readings/dashboard-summary/",
        {"zev_id": str(community.zev.pk), "date_from": DAY.isoformat(), "date_to": DAY.isoformat()},
    ).json()

    assert dashboard["participant_stats"]
    for stat in dashboard["participant_stats"]:
        row = series[(stat["participant_id"],)]
        assert row["total_kwh"] == pytest.approx(stat["total_consumed_kwh"], abs=0.001)
        assert row["local_kwh"] == pytest.approx(stat["from_zev_kwh"], abs=0.001)
        assert row["grid_kwh"] == pytest.approx(stat["from_grid_kwh"], abs=0.001)


def test_metering_point_grouping_names_the_meter_and_its_holder(admin_client, community):
    rows = rows_by(get(admin_client, community, direction="in"), "metering_point", "participant")

    assert rows[("a-ALICE", "Alice Muster")]["total_kwh"] == 8.0
    # The common-area meter is held by Carol but billed to everybody by weight.
    assert {participant for meter, participant in rows if meter == "a-COMMON"} == {
        "Alice Muster", "Bob Beispiel", "Carol Common", "Dan Producer",
    }


def test_filters_narrow_the_rows(admin_client, community):
    only_bob = get(admin_client, community, group_by="participant", participant=str(community.bob.pk))
    assert {r["participant"] for r in only_bob.json()["results"]} == {"Bob Beispiel"}

    one_meter = get(admin_client, community, metering_point=str(community.alice_mp.pk))
    assert {r["metering_point"] for r in one_meter.json()["results"]} == {"a-ALICE"}

    production_only = get(admin_client, community, group_by="zev", direction="out")
    assert {r["direction"] for r in production_only.json()["results"]} == {"out"}


def test_filters_only_split_the_meters_they_need(admin_client, community):
    with mock.patch("allocation.read_model.split_consumption", wraps=split_consumption) as split:
        alice = get(admin_client, community, direction="in", participant=str(community.alice.pk))
        assert split.call_count == 4  # her meter and the shared one, in two intervals
        split.reset_mock()
        shared = get(admin_client, community, direction="in", metering_point=str(community.common_mp.pk))
        assert split.call_count == 2

    assert sum(row["total_kwh"] for row in alice.json()["results"]) == 9.5
    assert sum(row["total_kwh"] for row in shared.json()["results"]) == 6.0


def test_a_filter_does_not_hide_an_inconsistent_reading_of_another_meter(admin_client, community):
    # Bob's reading distorts the community totals that Alice's energy is split against.
    community.bob_mp.readings.filter(timestamp=NOON_1).update(energy_kwh=-1)

    for filters in ({}, {"participant": str(community.alice.pk)}, {"metering_point": str(community.alice_mp.pk)}):
        response = get(admin_client, community, **filters)
        assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings"), filters


def test_unassigned_energy_is_kept_with_no_participant(admin_client, community):
    orphan = community.zev.metering_points.create(meter_id="a-ORPHAN")
    community.reading(orphan, datetime(2026, 6, 10, 10, 0, tzinfo=dt_timezone.utc), "1")

    rows = rows_by(get(admin_client, community, direction="in"), "metering_point", "participant")

    assert rows[("a-ORPHAN", None)]["total_kwh"] == 1.0


def test_hourly_buckets_are_swiss_hours(admin_client, community):
    rows = get(admin_client, community, granularity="hour", group_by="zev", direction="in").json()["results"]

    assert [r["bucket_start"] for r in rows] == ["2026-06-10T12:00:00+02:00"]
    assert rows[0]["total_kwh"] == 20.0
    assert rows[0]["hourly_load_coverage"] == "partial"


@pytest.mark.parametrize(
    ("start", "hours"),
    [(datetime(2026, 3, 28, 23, tzinfo=dt_timezone.utc), 23), (datetime(2026, 10, 24, 22, tzinfo=dt_timezone.utc), 25)],
)
def test_daily_and_mixed_intervals_rejected_for_hourly_load_on_clock_changes(admin_client, community, start, hours):
    day = (start.date() + timedelta(days=1)).isoformat()
    params = {"from": day, "to": day, "granularity": "hour", "direction": "in"}
    community.bob_mp.readings.create(timestamp=start, energy_kwh="24", resolution=ReadingResolution.DAILY)
    daily = get(admin_client, community, group_by="zev", **params)
    assert (daily.status_code, daily.json()["code"]) == (422, "insufficient_resolution")

    for hour in range(hours):
        community.alice_mp.readings.create(
            timestamp=start + timedelta(hours=hour), energy_kwh="1", resolution=ReadingResolution.HOURLY,
        )
    mixed = get(admin_client, community, group_by="zev", **params)
    assert (mixed.status_code, mixed.json()["code"]) == (422, "inconsistent_readings")

    client = APIClient()
    authenticate(client, community.alice_user)
    personal = get(client, community, group_by="participant", **params)
    assert (personal.status_code, personal.json()["code"]) == (422, "inconsistent_readings")


@pytest.mark.parametrize("group_by", ["zev", "participant"])
def test_load_requires_each_contributing_meter_to_cover_the_hour_once(admin_client, community, group_by):
    start = datetime(2026, 6, 11, 10, tzinfo=dt_timezone.utc)
    for hour, minutes in enumerate([(0, 30), (0,), (0, 30)]):
        ts = start + timedelta(hours=hour)
        for minute in (0, 30):
            community.alice_mp.readings.create(
                timestamp=ts + timedelta(minutes=minute), energy_kwh="1", resolution=ReadingResolution.HALF_HOUR,
            )
        for minute in minutes:
            community.common_mp.readings.create(
                timestamp=ts + timedelta(minutes=minute), energy_kwh="1", resolution=ReadingResolution.HALF_HOUR,
            )
    # A shifted half hour overlaps both halves, even though no quarter is missing.
    community.common_mp.readings.create(
        timestamp=start + timedelta(hours=2, minutes=15), energy_kwh="1", resolution=ReadingResolution.HALF_HOUR,
    )
    params = {"from": "2026-06-11", "to": "2026-06-11"}
    if group_by == "participant":
        params["participant"] = str(community.alice.pk)
    rows = get(admin_client, community, group_by=group_by, granularity="hour", **params).json()["results"]
    assert [row["hourly_load_coverage"] for row in rows] == ["complete", "partial", "partial"]


def test_fifteen_minute_buckets_keep_the_intervals_apart(admin_client, community):
    rows = get(admin_client, community, granularity="15min", group_by="zev", direction="in").json()["results"]

    assert [r["bucket_start"] for r in rows] == ["2026-06-10T12:00:00+02:00", "2026-06-10T12:15:00+02:00"]


@pytest.mark.parametrize("group_by", ["zev", "participant"])
def test_recorded_zero_is_kept_only_for_its_direction(community, group_by):
    client = APIClient()
    authenticate(client, community.manager if group_by == "zev" else community.alice_user)
    community.reading(community.alice_mp, datetime(2026, 6, 11, 10, tzinfo=dt_timezone.utc), "0")
    community.reading(community.dan_mp, datetime(2026, 6, 11, 12, tzinfo=dt_timezone.utc), "0", ReadingDirection.OUT)

    rows = get(
        client, community, group_by=group_by, granularity="hour",
        **{"from": "2026-06-11", "to": "2026-06-11"},
    ).json()["results"]

    expected = [("2026-06-11T12:00:00+02:00", "in", 0.0)]
    if group_by == "zev":
        expected.append(("2026-06-11T14:00:00+02:00", "out", 0.0))
    assert [(row["bucket_start"], row["direction"], row["total_kwh"]) for row in rows] == expected


@pytest.mark.parametrize("group_by", ["zev", "participant"])
@pytest.mark.parametrize("granularity", ["hour", "15min"])
def test_repeated_swiss_hour_stays_separate_in_one_series(admin_client, community, group_by, granularity):
    for hour, energy in [(0, "2"), (1, "3")]:
        community.reading(community.alice_mp, datetime(2026, 10, 25, hour, tzinfo=dt_timezone.utc), energy)

    rows = get(
        admin_client, community, group_by=group_by, granularity=granularity, direction="in",
        **{"from": "2026-10-25", "to": "2026-10-25"},
    ).json()["results"]

    assert [(row["bucket_start"], row["total_kwh"]) for row in rows] == [
        ("2026-10-25T02:00:00+02:00", 2.0),
        ("2026-10-25T02:00:00+01:00", 3.0),
    ]


@pytest.mark.parametrize(
    ("ts", "granularity", "expected"),
    [
        # The day of the spring DST change: 23 hours long, boundaries follow local midnight.
        (datetime(2026, 3, 28, 23, 30, tzinfo=dt_timezone.utc), "day", "2026-03-29T00:00:00+01:00"),
        (datetime(2026, 3, 29, 21, 59, tzinfo=dt_timezone.utc), "day", "2026-03-29T00:00:00+01:00"),
        (datetime(2026, 3, 29, 22, 0, tzinfo=dt_timezone.utc), "day", "2026-03-30T00:00:00+02:00"),
        # 23:30 UTC on 31 Jan is already 00:30 on 1 Feb in Switzerland, so it belongs to February.
        (datetime(2026, 1, 31, 23, 30, tzinfo=dt_timezone.utc), "month", "2026-02-01T00:00:00+01:00"),
        (datetime(2026, 6, 10, 12, 0, tzinfo=dt_timezone.utc), "week", "2026-06-08T00:00:00+02:00"),
        (datetime(2026, 6, 10, 12, 0, tzinfo=dt_timezone.utc), "month", "2026-06-01T00:00:00+02:00"),
        (datetime(2026, 6, 10, 12, 0, tzinfo=dt_timezone.utc), "year", "2026-01-01T00:00:00+01:00"),
        # The two 02:00 hours of the autumn change stay apart.
        (datetime(2026, 10, 25, 0, 30, tzinfo=dt_timezone.utc), "hour", "2026-10-25T02:00:00+02:00"),
        (datetime(2026, 10, 25, 1, 30, tzinfo=dt_timezone.utc), "hour", "2026-10-25T02:00:00+01:00"),
        (datetime(2026, 6, 10, 10, 7, tzinfo=dt_timezone.utc), "15min", "2026-06-10T12:00:00+02:00"),
    ],
)
def test_bucket_start_follows_swiss_civil_time(ts, granularity, expected):
    assert bucket_start(ts, granularity).isoformat() == expected


@pytest.mark.parametrize(
    ("start", "hours"),
    [(datetime(2026, 3, 28, 23, tzinfo=dt_timezone.utc), 23), (datetime(2026, 10, 24, 22, tzinfo=dt_timezone.utc), 25)],
)
def test_clock_change_day_in_hourly_csv(admin_client, community, start, hours):
    for offset in range(hours):
        community.reading(community.alice_mp, start + timedelta(hours=offset), "0")
    day = (start.date() + timedelta(days=1)).isoformat()
    response = get(
        admin_client, community, group_by="zev", granularity="hour", format="csv",
        **{"from": day, "to": day},
    )
    lines = response.content.decode().splitlines()[1:]
    assert len(lines) == hours
    assert all(",,,,in,0.0,0.0,0.0," in line for line in lines)
    assert [line.split(",")[0] for line in lines if "T02:" in line] == (
        [] if hours == 23 else ["2026-10-25T02:00:00+02:00", "2026-10-25T02:00:00+01:00"]
    )


def test_sparse_hourly_totals_only_include_available_readings(admin_client, community):
    # Four measured zeros, an absent hour, one missing quarter and one missing contributor.
    for hour, quarters, meters, kwh in [
        (11, 4, [community.alice_mp, community.bob_mp], "0"),
        (13, 3, [community.alice_mp, community.bob_mp], "1"),
        (14, 4, [community.alice_mp], "1"),
    ]:
        for quarter in range(quarters):
            for meter in meters:
                community.reading(meter, datetime(2026, 6, 11, hour, 15 * quarter, tzinfo=dt_timezone.utc), kwh)

    params = {"from": "2026-06-11", "to": "2026-06-11", "direction": "in"}
    rows = get(admin_client, community, group_by="zev", granularity="hour", **params).json()["results"]
    assert [(r["bucket_start"][11:13], r["total_kwh"]) for r in rows] == [("13", 0.0), ("15", 6.0), ("16", 4.0)]
    assert [r["hourly_load_coverage"] for r in rows] == ["complete", "partial", "complete"]
    intervals = get(admin_client, community, group_by="metering_point", granularity="15min", **params).json()["results"]
    assert [sum(row["bucket_start"][11:13] == h for row in intervals) for h in ("13", "14", "15", "16")] == [8, 0, 6, 4]


def test_csv_has_a_header_and_one_row_per_record(admin_client, community):
    response = get(admin_client, community, group_by="zev", format="csv")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    lines = response.content.decode().splitlines()
    assert lines[0] == (
        "bucket_start,metering_point,participant,participant_id,direction,"
        "total_kwh,local_kwh,grid_kwh,feed_in_kwh,source"
    )
    assert lines[1].startswith("2026-06-10T00:00:00+02:00,,,,in,20.0,12.0,8.0,,metering")
    assert len(lines) == 3


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"granularity": "15min", "from": "2026-06-01", "to": "2026-06-30"}, "range_too_large"),
        ({"granularity": "day", "from": "2025-01-01", "to": "2026-06-30"}, "range_too_large"),
        ({"from": "2026-06-10", "to": "2026-06-01"}, "invalid_range"),
    ],
)
def test_span_limits(admin_client, community, params, code):
    response = get(admin_client, community, **params)

    assert response.status_code == 400
    assert response.json()["code"] == code


def test_reading_budget_refuses_a_range_that_is_too_expensive(admin_client, community):
    with override_settings(ANALYTICS_MAX_READINGS=3):
        response = get(admin_client, community)

    assert response.status_code == 400
    assert response.json()["code"] == "range_too_large"
    assert "Narrow the range" in response.json()["detail"]


def test_row_cap(admin_client, community):
    with override_settings(ANALYTICS_MAX_ROWS=2):
        response = get(admin_client, community)

    assert response.status_code == 400
    assert response.json()["code"] == "too_many_rows"


def test_inconsistent_readings_are_reported_not_a_server_error(admin_client, community):
    community.reading(community.zev.metering_points.create(meter_id="a-BAD"), datetime(2026, 6, 10, 10, 0, tzinfo=dt_timezone.utc), "-1")

    for params in ({}, {"group_by": "zev", "granularity": "hour"}):
        response = get(admin_client, community, **params)
        assert response.status_code == 422
        assert response.json()["code"] == "inconsistent_readings"


@pytest.mark.parametrize(
    "params",
    [
        {"granularity": "decade"},
        {"group_by": "building"},
        {"direction": "sideways"},
        {"from": "yesterday"},
        {"participant": "not-a-uuid"},
        {"group_by": "zev", "participant": "00000000-0000-0000-0000-000000000001"},
    ],
)
def test_invalid_parameters_are_400(admin_client, community, params):
    assert get(admin_client, community, **params).status_code == 400


def test_from_and_to_are_required(admin_client, community):
    response = admin_client.get(URL, {"zev": str(community.zev.pk)})

    assert response.status_code == 400
    assert set(response.json()) == {"from", "to"}


def test_unknown_zev_is_404(admin_client, community):
    response = admin_client.get(URL, {"zev": "00000000-0000-0000-0000-000000000001", "from": "2026-06-10", "to": "2026-06-10"})

    assert response.status_code == 404


def test_dates_outside_the_data_give_an_empty_series(admin_client, community):
    response = get(admin_client, community, **{"from": "2026-05-01", "to": "2026-05-02"})

    assert response.status_code == 200
    assert response.json()["results"] == []
    assert date.fromisoformat(response.json()["meta"]["from"]) == date(2026, 5, 1)


def test_mixed_pool_cannot_turn_one_hour_into_three_kwh_each_way(admin_client, community):
    start = NOON_1 + timedelta(days=1)
    for quarter in range(4):
        community.reading(community.alice_mp, start + timedelta(minutes=15 * quarter), "1")
    production = community.reading(community.dan_mp, start, "4", ReadingDirection.OUT)
    production.resolution = "hourly"
    production.save(update_fields=["resolution"])

    dates = {"from": "2026-06-11", "to": "2026-06-11"}
    for filters in (
        {"group_by": "zev", "granularity": "hour"},
        {"group_by": "participant", "participant": str(community.alice.id), "direction": "in"},
        {"metering_point": str(community.alice_mp.id)},
    ):
        response = get(admin_client, community, **dates, **filters)
        assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings")
    csv = get(admin_client, community, **dates, group_by="zev", format="csv")
    assert csv.status_code == 422
    assert csv["Content-Type"].startswith("text/csv")
    assert len(csv.content.decode().splitlines()) == 1
    assert "measurement interval" in csv.content.decode()
    # The previous date is still internally consistent.
    assert get(admin_client, community, group_by="zev").status_code == 200


@pytest.mark.parametrize("resolution", ["30min", "hourly", "daily"])
def test_requested_buckets_cannot_split_a_coarser_reading(admin_client, community, resolution):
    ts = datetime(2026, 6, 10, 22, tzinfo=dt_timezone.utc)  # Swiss midnight
    reading = community.reading(community.alice_mp, ts, "24")
    reading.resolution = resolution
    reading.save(update_fields=["resolution"])
    dates = {"from": "2026-06-11", "to": "2026-06-11"}
    for grouping in ("zev", "participant", "metering_point"):
        params = {**dates, "group_by": grouping}
        quarter = get(admin_client, community, **params, granularity="15min")
        assert (quarter.status_code, quarter.json()["code"]) == (422, "insufficient_resolution")
        hour = get(admin_client, community, **params, granularity="hour")
        if resolution == "daily":
            assert (hour.status_code, hour.json()["code"]) == (422, "insufficient_resolution")
        else:
            assert hour.json()["results"][0]["total_kwh"] == 24
        day = get(admin_client, community, **params, granularity="day")
        assert day.json()["results"][0]["total_kwh"] == 24


def test_inconsistent_pool_does_not_bypass_aggregate_suppression(community):
    community.dan_mp.readings.update(energy_kwh=-1)
    client = APIClient()
    authenticate(client, community.alice_user)
    with override_settings(ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE=5):
        response = get(client, community, group_by="zev")
        assert (response.status_code, response.json()["code"]) == (403, "aggregate_suppressed")
    response = get(client, community, group_by="participant", direction="in")
    assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings")
    assert community.dan_mp.meter_id not in response.json()["detail"]


def test_whole_community_rejects_a_negative_contributor_even_when_its_total_is_positive(admin_client, community):
    community.bob_mp.readings.filter(timestamp=NOON_1).update(energy_kwh=-1)
    for direction in ("out", "in"):
        response = get(admin_client, community, group_by="zev", direction=direction)
        assert (response.status_code, response.json()["code"]) == (422, "inconsistent_readings")
    # An ineligible historical mismatch never belonged to the physical pool.
    community.bob_mp.readings.filter(timestamp=NOON_1).update(direction="out", resolution="legacy")
    assert get(admin_client, community, group_by="zev").status_code == 200


def test_split_at_reading_cap_preserves_interval_change_and_empty_days(admin_client, community):
    # Scale down the cap instead of inserting hundreds of thousands of readings.
    following = NOON_1 + timedelta(days=2)
    production = community.reading(community.dan_mp, following, "4", ReadingDirection.OUT)
    production.resolution = "hourly"
    production.save(update_fields=["resolution"])

    def series(start, end):
        return get(admin_client, community, group_by="zev", granularity="hour", **{"from": start, "to": end})

    full = series("2026-06-10", "2026-06-12")
    assert full.status_code == 200
    with override_settings(ANALYTICS_MAX_READINGS=8):
        assert series("2026-06-10", "2026-06-12").json()["code"] == "range_too_large"
        parts = [series(day, day).json()["results"] for day in ("2026-06-10", "2026-06-11", "2026-06-12")]
    assert parts[1] == []
    assert parts[0] + parts[2] == full.json()["results"]


@pytest.mark.django_db(transaction=True)
def test_attribution_keeps_the_same_snapshot_as_the_pool(admin_client, community):
    from django.db import connection

    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL isolation level")

    from allocation.read_model import iter_allocated_readings

    def attributed(*args, **kwargs):
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_isolation")
            assert cursor.fetchone()[0] == "repeatable read"
        return iter_allocated_readings(*args, **kwargs)

    with mock.patch("analytics.dataset.iter_allocated_readings", side_effect=attributed) as read:
        assert get(admin_client, community, group_by="participant").status_code == 200
    assert read.called
