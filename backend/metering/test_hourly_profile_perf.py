"""Hourly profile cost: shares resolve once per meter and civil day, and the
query count does not grow with the number of readings."""

from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from allocation.validity import period_window
from metering import analytics
from metering.models import MeterReading, ReadingDirection
from testing.helpers import create_managed_zev
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType, Participant

DAY1 = date(2026, 1, 1)


class HourlyProfileCostTests(TestCase):
    def test_cost_grows_with_meter_days_not_readings(self):
        zev = create_managed_zev(name="HP Perf ZEV", zev_type="vzev", invoice_prefix="HP")
        alice = Participant.objects.create(
            zev=zev, first_name="Alice", last_name="Perf", email="hp.alice@example.com", valid_from=DAY1,
        )
        meter = MeteringPoint.objects.create(zev=zev, meter_id="HP-1", meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(metering_point=meter, participant=alice, valid_from=DAY1)
        start, _ = period_window(DAY1, DAY1)
        MeterReading.objects.bulk_create(
            MeterReading(metering_point=meter, timestamp=start + timedelta(minutes=15 * i),
                         energy_kwh=Decimal("0.25"), direction=ReadingDirection.IN)
            for i in range(3 * 96)
        )
        costs = []
        for last_day in (DAY1, DAY1 + timedelta(days=2)):
            with CaptureQueriesContext(connection) as queries, mock.patch.object(
                analytics, "_distribute_reading", wraps=analytics._distribute_reading,
            ) as distribute:
                result = analytics.compute_hourly_profile(
                    zev.id, [alice.id], *period_window(DAY1, last_day), DAY1, last_day,
                )
            self.assertIsNotNone(result["hourly_profile"])
            costs.append((len(queries), distribute.call_count))
        # The same queries for one day and three; one share resolution per meter and day.
        self.assertEqual(costs, [(costs[0][0], 1), (costs[0][0], 3)])
