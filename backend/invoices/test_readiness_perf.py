"""Readiness and the period overview read reading days through ``reading_days``: an index probe per
point and day on PostgreSQL, a ``TruncDate`` aggregate elsewhere. Both CI legs run these tests."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from invoices.readiness import compute_readiness, compute_readiness_many, reading_days
from invoices.test_helpers import make_participant, make_user, make_zev
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from testing.helpers import authenticate
from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType


def _utc(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc)


def _read(mp, *instants):
    MeterReading.objects.bulk_create(
        MeterReading(metering_point=mp, timestamp=ts, energy_kwh=Decimal("1.0000"),
                     direction=ReadingDirection.IN, resolution=ReadingResolution.FIFTEEN_MIN)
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
        self.assertEqual(row["missing_meter_details"], [{"meter_id": self.mp.meter_id, "missing_days": 29}])
        self.assertEqual(rows[str(member.pk)]["metering_points_total"], 0)
        self.assertEqual(rows[str(member.pk)]["generation_eligibility"]["state"], "eligible")
        metering = steps["metering"]
        self.assertEqual((metering["total"], metering["count"]), (1, 1))
        self.assertEqual(metering["detail_data"], {
            "missing_days": 29,
            "meters": [{"meter_id": self.mp.meter_id, "missing_days": 29, "from": "2026-01-01", "to": "2026-01-31"}],
            "more_meters": 0,
        })

    def test_disjoint_windows_skip_unassigned_days_and_keep_distinct_points(self):
        holder = make_participant(self.zev)
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 2))
        self.mp.assignments.create(participant=holder, valid_from=date(2026, 1, 30))
        self.other.assignments.create(participant=holder, valid_from=date(2026, 1, 31))
        _read(self.mp, _utc(1, 1, 12), _utc(1, 16, 12), _utc(1, 31, 12))  # Jan 16 is unassigned.

        rows, steps = self._january_coverage()
        row = rows[str(holder.pk)]
        self.assertEqual((row["metering_points_total"], row["metering_points_with_data"]), (2, 0))
        self.assertEqual(row["missing_meter_ids"], [self.other.meter_id, self.mp.meter_id])
        self.assertEqual(row["missing_meter_details"], [
            {"meter_id": self.other.meter_id, "missing_days": 1},
            {"meter_id": self.mp.meter_id, "missing_days": 2},
        ])
        self.assertEqual(steps["metering"]["detail_data"]["missing_days"], 3)
        self.assertCountEqual(steps["metering"]["detail_data"]["meters"], [
            {"meter_id": self.mp.meter_id, "missing_days": 2, "from": "2026-01-02", "to": "2026-01-30"},
            {"meter_id": self.other.meter_id, "missing_days": 1, "from": "2026-01-31", "to": "2026-01-31"},
        ])
        self.assertEqual(steps["assignments"]["count"], 1)

        _read(self.mp, _utc(1, 2, 12), _utc(1, 30, 12))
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
        for holder, missing in ((first, 10), (second, 20)):
            row = rows[str(holder.pk)]
            self.assertEqual(row["metering_points_total"], 1)
            self.assertEqual(row["missing_meter_details"], [{"meter_id": self.mp.meter_id, "missing_days": missing}])
        metering = steps["metering"]
        self.assertEqual((metering["total"], metering["count"]), (1, 1))
        self.assertEqual(metering["detail_data"]["missing_days"], 30)

    def test_days_are_swiss_civil_days(self):
        _read(self.mp, _utc(2, 28, 22, 30),  # 23:30 on 28 February, before the range
              _utc(3, 28, 23), _utc(3, 29, 21, 59),  # both on 29 March, the 23-hour DST day
              _utc(3, 31, 22, 30),  # 00:30 on 1 April
              _utc(4, 1, 22))  # midnight on 2 April, after the range
        _read(self.other, _utc(2, 28, 23))  # midnight on 1 March
        self.assertEqual(reading_days([self.mp.pk, self.other.pk, self.empty.pk], date(2026, 3, 1), date(2026, 4, 1)),
                         {self.mp.pk: {date(2026, 3, 29), date(2026, 4, 1)}, self.other.pk: {date(2026, 3, 1)}})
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
        self.assertEqual(compute_readiness_many(self.zev, [january[0], february[0]]),
                         [compute_readiness(self.zev, *january), compute_readiness(self.zev, *february)])
