"""Chart data: the civil-day fast path (PostgreSQL, up to ten years) gives the TruncDay buckets
on both clock changes and a month edge, in one reading query without a join
or a per-reading time zone conversion."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import UserRole
from metering.models import MeterReading, ReadingDirection
from testing.helpers import authenticate as auth, create_managed_zev, make_user
from zev.models import MeteringPoint, MeteringPointType


class ChartDataCivilDayTests(TestCase):
    client_class = APIClient

    def test_fast_path_matches_the_truncday_path_in_one_plain_reading_query(self):
        owner = make_user("chart_perf_owner", UserRole.USER)
        zev = create_managed_zev(name="Chart Perf ZEV", owner=owner, zev_type="vzev", invoice_prefix="CP")
        meter = MeteringPoint.objects.create(zev=zev, meter_id="CP-1", meter_type=MeteringPointType.BIDIRECTIONAL)
        # Hourly readings across local midnights around the month edge and both 2026 clock changes.
        MeterReading.objects.bulk_create(
            MeterReading(
                metering_point=meter, timestamp=start + timedelta(hours=hour), energy_kwh=Decimal(hour + 1),
                direction=ReadingDirection.OUT if hour % 3 == 0 else ReadingDirection.IN,
            )
            for start in (datetime(2026, 2, 28, 20, tzinfo=timezone.utc),
                          datetime(2026, 3, 28, 20, tzinfo=timezone.utc),
                          datetime(2026, 10, 24, 20, tzinfo=timezone.utc))
            for hour in range(52)
        )
        auth(self.client, owner)
        for bucket, count in (("day", 12), ("month", 3)):
            params = {"zev_id": str(zev.id), "date_from": "2026-02-01", "date_to": "2026-11-30", "bucket": bucket}
            with self.subTest(bucket=bucket):
                with CaptureQueriesContext(connection) as ctx:
                    fast = self.client.get("/api/v1/metering/readings/chart-data/", params).json()
                # Read now: the next request clears the connection's query log.
                sql = [q["sql"] for q in ctx.captured_queries if "metering_meterreading" in q["sql"]]
                with mock.patch.object(connection, "vendor", "other"):
                    slow = self.client.get("/api/v1/metering/readings/chart-data/", params).json()
                self.assertEqual(fast, slow)
                self.assertEqual(len(fast), count)
                self.assertEqual(len(sql), 1)
                self.assertNotIn("JOIN", sql[0])
                if connection.vendor == "postgresql":
                    self.assertNotIn("AT TIME ZONE", sql[0])

    def test_a_span_over_ten_years_groups_with_truncday(self):
        owner = make_user("chart_span_owner", UserRole.USER)
        zev = create_managed_zev(name="Chart Span ZEV", owner=owner, zev_type="vzev", invoice_prefix="CS")
        meter = MeteringPoint.objects.create(zev=zev, meter_id="CS-1", meter_type=MeteringPointType.CONSUMPTION)
        MeterReading.objects.create(
            metering_point=meter, timestamp=datetime(2026, 3, 29, 1, tzinfo=timezone.utc),
            energy_kwh=Decimal(1), direction=ReadingDirection.IN,
        )
        auth(self.client, owner)
        params = {"zev_id": str(zev.id), "date_from": "1900-01-01", "date_to": "2099-12-31"}
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get("/api/v1/metering/readings/chart-data/", params)
        self.assertEqual(resp.json(), [{"bucket": "2026-03-29T00:00:00+01:00", "in_kwh": 1.0, "out_kwh": 0.0}])
        self.assertFalse(any("DATE_BIN" in q["sql"] for q in ctx.captured_queries))
