"""Billing coverage, assignment windows and query counts on both supported databases."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from allocation.validity import period_start_dt
from invoices.readiness import compute_readiness, compute_readiness_many
from invoices.test_helpers import make_participant, make_user, make_zev
from metering.coverage import reading_days
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from testing.helpers import authenticate
from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType


def _utc(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


def _read(mp, *instants, resolution=ReadingResolution.FIFTEEN_MIN, direction=ReadingDirection.IN):
    MeterReading.objects.bulk_create(
        MeterReading(metering_point=mp, timestamp=ts, energy_kwh=Decimal("1.0000"),
                     direction=direction, resolution=resolution)
        for ts in instants
    )


class ReadingDaysTests(TestCase):
    def setUp(self):
        self.owner = make_user("rdp_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Probe ZEV")
        self.mp, self.other, self.empty = (
            MeteringPoint.objects.create(zev=self.zev, meter_id=f"CH-P-{n}", meter_type=MeteringPointType.CONSUMPTION)
            for n in range(3)
        )

    def _january_coverage(self):
        client = APIClient()
        authenticate(client, self.owner)
        params = {"zev_id": str(self.zev.pk), "period_start": "2026-01-01", "period_end": "2026-01-31"}
        overview = client.get("/api/v1/invoices/invoices/period-overview/", params)
        readiness = client.get("/api/v1/invoices/invoices/readiness/", params)
        self.assertEqual(overview.status_code, 200)
        self.assertEqual(readiness.status_code, 200)
        rows = {row["participant_id"]: row for row in overview.data["rows"]}
        steps = {step["key"]: step for step in readiness.data["steps"]}
        return rows, steps

    def test_one_quarter_hour_per_day_warns_without_blocking_generation(self):
        holder = make_participant(self.zev)
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 1))
        _read(self.mp, *(_utc(1, day, 12) for day in range(1, 32)))

        rows, steps = self._january_coverage()
        self.assertEqual(steps["metering"]["status"], "warn")
        self.assertIn("31 partial days", steps["metering"]["detail"])
        self.assertNotIn("0 missing", steps["metering"]["detail"])
        detail = steps["metering"]["detail_data"]
        self.assertEqual((detail["missing_days"], detail["partial_days"]), (0, 31))
        row = rows[str(holder.pk)]
        self.assertFalse(row["metering_data_complete"])
        self.assertEqual(row["missing_meter_details"], [
            {"meter_id": self.mp.meter_id, "missing_days": 0, "partial_days": 31},
        ])
        self.assertEqual(row["generation_eligibility"]["state"], "eligible")

        client = APIClient()
        authenticate(client, self.owner)
        response = client.get("/api/v1/metering/readings/data-quality-status/", {
            "zev_id": str(self.zev.pk), "date_from": "2026-01-01", "date_to": "2026-01-31",
        })
        point = next(p for p in response.data["metering_points"] if p["id"] == str(self.mp.pk))
        self.assertEqual(point["days_with_data"], 31)
        self.assertEqual(point["data_completeness"], 0)
        self.assertEqual(point["partial_days"], 31)
        self.assertEqual(point["severity"], "red")
        self.assertEqual(point["gaps"], [
            {"start_date": "2026-01-01", "end_date": "2026-01-31", "duration_days": 31, "kind": "partial"},
        ])

    def test_production_outage_inside_short_assignment_clears_after_backfill(self):
        self.mp.meter_type = MeteringPointType.PRODUCTION
        self.mp.save()
        day = date(2026, 1, 15)
        holder = make_participant(self.zev)
        self.mp.assignments.create(participant=holder, valid_from=day, valid_to=day)
        slots = [period_start_dt(day) + timedelta(minutes=15 * i) for i in range(96)]
        _read(self.mp, *slots[:48], direction=ReadingDirection.OUT)
        rows, steps = self._january_coverage()
        self.assertEqual(steps["metering"]["detail_data"]["meters"], [{
            "meter_id": self.mp.meter_id, "missing_days": 0, "partial_days": 1,
            "from": day.isoformat(), "to": day.isoformat(),
        }])
        self.assertFalse(rows[str(holder.pk)]["metering_data_complete"])
        _read(self.mp, *slots[48:], direction=ReadingDirection.OUT)
        rows, steps = self._january_coverage()
        self.assertTrue(rows[str(holder.pk)]["metering_data_complete"])
        self.assertEqual(steps["metering"]["status"], "ok")

    def test_mode_switch_counts_one_point_and_one_gap(self):
        holder = make_participant(self.zev)
        member = make_participant(self.zev, first="Other")
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 15),
                                   allocation_mode=AllocationMode.PERSONAL)
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 16), valid_to=date(2026, 1, 31),
                                   allocation_mode=AllocationMode.COMMUNITY)
        _read(self.mp, _utc(1, 5, 12), _utc(1, 20, 12))

        rows, steps = self._january_coverage()
        row = rows[str(holder.pk)]
        self.assertEqual((row["metering_points_total"], row["metering_points_with_data"]), (1, 0))
        self.assertFalse(row["metering_data_complete"])
        self.assertEqual(row["metering_point_labels"], [self.mp.meter_id])
        self.assertEqual(row["missing_meter_ids"], [self.mp.meter_id])
        self.assertEqual(row["missing_meter_details"], [{"meter_id": self.mp.meter_id, "missing_days": 29, "partial_days": 2}])
        self.assertEqual(rows[str(member.pk)]["metering_points_total"], 0)
        self.assertEqual(rows[str(member.pk)]["generation_eligibility"]["state"], "eligible")
        metering = steps["metering"]
        self.assertEqual((metering["total"], metering["count"]), (1, 1))
        self.assertEqual(metering["detail_data"], {
            "missing_days": 29,
            "partial_days": 2,
            "meters": [{"meter_id": self.mp.meter_id, "missing_days": 29, "partial_days": 2,
                        "from": "2026-01-01", "to": "2026-01-31"}],
            "more_meters": 0,
        })

    def test_disjoint_windows_skip_unassigned_days_and_keep_distinct_points(self):
        holder = make_participant(self.zev)
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 2))
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 30))
        self.other.assignments.create(participant=holder, valid_from=date(2026, 1, 31))
        _read(self.mp, _utc(1, 1, 12), _utc(1, 16, 12), _utc(1, 31, 12), resolution=ReadingResolution.DAILY)
        # Jan 16 is unassigned.

        rows, steps = self._january_coverage()
        row = rows[str(holder.pk)]
        self.assertEqual((row["metering_points_total"], row["metering_points_with_data"]), (2, 0))
        self.assertEqual(row["missing_meter_ids"], [self.other.meter_id, self.mp.meter_id])
        self.assertEqual(row["missing_meter_details"], [
            {"meter_id": self.other.meter_id, "missing_days": 1, "partial_days": 0},
            {"meter_id": self.mp.meter_id, "missing_days": 2, "partial_days": 0},
        ])
        self.assertEqual(steps["metering"]["detail_data"]["missing_days"], 3)
        self.assertCountEqual(steps["metering"]["detail_data"]["meters"], [
            {"meter_id": self.mp.meter_id, "missing_days": 2, "partial_days": 0, "from": "2026-01-02", "to": "2026-01-30"},
            {"meter_id": self.other.meter_id, "missing_days": 1, "partial_days": 0, "from": "2026-01-31", "to": "2026-01-31"},
        ])
        self.assertEqual(steps["assignments"]["count"], 1)

        _read(self.mp, _utc(1, 2, 12), _utc(1, 30, 12), resolution=ReadingResolution.DAILY)
        rows, steps = self._january_coverage()
        row = rows[str(holder.pk)]
        self.assertEqual((row["metering_points_total"], row["metering_points_with_data"]), (2, 1))
        self.assertEqual(row["missing_meter_ids"], [self.other.meter_id])
        self.assertEqual((steps["metering"]["total"], steps["metering"]["count"]), (2, 1))

    def test_handover_separates_holder_days_but_counts_one_point_in_readiness(self):
        first = make_participant(self.zev)
        second = make_participant(self.zev, first="New")
        self.mp.assignments.create(participant=first, valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 10))
        self.mp.assignments.create(participant=second, valid_from=date(2026, 1, 11))
        _read(self.mp, _utc(1, 10, 23), _utc(1, 11, 12))  # Both on Jan 11 in Switzerland.

        rows, steps = self._january_coverage()
        for holder, missing, partial in ((first, 10, 0), (second, 20, 1)):
            row = rows[str(holder.pk)]
            self.assertEqual(row["metering_points_total"], 1)
            self.assertEqual(row["missing_meter_details"], [
                {"meter_id": self.mp.meter_id, "missing_days": missing, "partial_days": partial},
            ])
        metering = steps["metering"]
        self.assertEqual((metering["total"], metering["count"]), (1, 1))
        self.assertEqual(metering["detail_data"]["missing_days"], 30)
        self.assertEqual(metering["detail_data"]["partial_days"], 1)

    def test_days_are_swiss_civil_days(self):
        _read(self.mp, _utc(2, 28, 22, 30),  # 23:30 on 28 February, before the range
              _utc(3, 28, 23), _utc(3, 29, 21, 59),  # both on 29 March, the 23-hour DST day
              _utc(3, 31, 22, 30),  # 00:30 on 1 April
              _utc(4, 1, 22))  # midnight on 2 April, after the range
        _read(self.other, _utc(2, 28, 23))  # midnight on 1 March
        with self.assertNumQueries(1):
            days = reading_days([self.mp.pk, self.other.pk, self.empty.pk], date(2026, 3, 1), date(2026, 4, 1))
        self.assertEqual({mp: d.counts for mp, d in days.items()}, {
            self.mp.pk: {date(2026, 3, 29): 2, date(2026, 4, 1): 1}, self.other.pk: {date(2026, 3, 1): 1},
        })
        self.assertEqual(reading_days([], date(2026, 3, 1), date(2026, 4, 1)), {})

    def test_readiness_counts_readings_on_days_no_assignment_covers(self):
        self.zev.start_date, self.zev.billing_interval = date(2026, 1, 1), "monthly"
        self.zev.save()
        participant = make_participant(self.zev)
        # Held in January and from 11 February: 1-10 February has no holder.
        MeteringPointAssignment.objects.create(metering_point=self.mp, participant=participant,
                                               valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 31))
        MeteringPointAssignment.objects.create(metering_point=self.mp, participant=participant,
                                               valid_from=date(2026, 2, 11))
        # Daily up to 20 February, twice on 5 February: readings are counted, not days.
        _read(self.mp, _utc(2, 5, 12), *(_utc(1, 1, 10) + timedelta(days=n) for n in range(51)))
        january, february = (date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 2, 1), date(2026, 2, 28))
        steps = {step["key"]: step for step in compute_readiness(self.zev, *february)["steps"]}
        self.assertEqual(steps["assignments"]["detail_data"], {"unassigned_readings": 11, "unassigned_days": 10})
        self.assertEqual(steps["metering"]["detail_data"]["missing_days"], 8)
        self.assertEqual(steps["metering"]["detail_data"]["partial_days"], 10)
        self.assertEqual(compute_readiness_many(self.zev, [january[0], february[0]]),
                         [compute_readiness(self.zev, *january), compute_readiness(self.zev, *february)])
