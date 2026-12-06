"""Dashboard summary cost: distributions resolve once per meter and civil day,
and the query count does not grow with the number of readings."""

from datetime import date, datetime
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import UserRole
from metering import analytics
from metering.models import MeterReading, ReadingDirection
from testing.helpers import authenticate as auth, create_managed_zev, make_user
from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType, Participant


class DashboardSummaryCostTests(TestCase):
    client_class = APIClient

    def test_cost_grows_with_meter_days_not_readings(self):
        owner, alice_user = make_user("dsp_owner", UserRole.USER), make_user("dsp_alice", UserRole.USER)
        zev = create_managed_zev(name="DS Perf ZEV", owner=owner, zev_type="vzev", invoice_prefix="DSP")
        alice = Participant.objects.create(
            zev=zev, user=alice_user, first_name="Alice", last_name="Perf", email="dsp@example.com",
            valid_from=date(2026, 1, 1),
        )
        for meter_type, mode, direction in (
            (MeteringPointType.CONSUMPTION, AllocationMode.PERSONAL, ReadingDirection.IN),
            (MeteringPointType.CONSUMPTION, AllocationMode.COMMUNITY, ReadingDirection.IN),
            (MeteringPointType.PRODUCTION, AllocationMode.PERSONAL, ReadingDirection.OUT),
        ):
            mp = MeteringPoint.objects.create(zev=zev, meter_id=f"DSP-{mode}-{direction}", meter_type=meter_type)
            MeteringPointAssignment.objects.create(
                metering_point=mp, participant=alice, valid_from=date(2026, 1, 1), allocation_mode=mode,
            )
            MeterReading.objects.bulk_create(
                MeterReading(
                    metering_point=mp, timestamp=datetime(2026, 1, day, hour, tzinfo=ZoneInfo("Europe/Zurich")),
                    energy_kwh=Decimal("0.3127"), direction=direction,
                )
                for day in (1, 2) for hour in (0, 12, 23)
            )
        for user, params in (
            (owner, {"zev_id": str(zev.id)}),
            (owner, {"zev_id": str(zev.id), "participant_id": str(alice.id)}),
            (alice_user, {}),
        ):
            auth(self.client, user)
            counts = []
            for days in (1, 2):
                with CaptureQueriesContext(connection) as queries, mock.patch.object(
                    analytics, "_distribute_reading", wraps=analytics._distribute_reading,
                ) as distribute:
                    resp = self.client.get("/api/v1/metering/readings/dashboard-summary/", {
                        "date_from": "2026-01-01", "date_to": f"2026-01-0{days}", **params,
                    })
                self.assertEqual(resp.status_code, 200, resp.data)
                self.assertEqual(distribute.call_count, 3 * days, (params, days))
                counts.append(len(queries))
            self.assertEqual(counts[0], counts[1], params)
