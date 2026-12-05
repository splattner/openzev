"""Readiness and the period overview read reading days through ``reading_days``: an index probe per
point and day on PostgreSQL, a ``TruncDate`` aggregate elsewhere. Both CI legs run these tests."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase

from accounts.models import UserRole
from invoices.readiness import compute_readiness, compute_readiness_many, reading_days
from invoices.test_helpers import make_participant, make_user, make_zev
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType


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
        self.zev = make_zev(make_user("rdp_owner", UserRole.USER), "Probe ZEV")
        self.mp, self.other, self.empty = (
            MeteringPoint.objects.create(zev=self.zev, meter_id=f"CH-P-{n}", meter_type=MeteringPointType.CONSUMPTION)
            for n in range(3)
        )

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
