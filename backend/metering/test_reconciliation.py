"""Physical balance uses complete, aligned evidence only, independently of who pays."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from allocation.validity import period_window
from metering.models import BoundaryMeter, BoundaryReading, MeterReading, QuarantinedReading, ReconciliationProfile
from metering.reconciliation import reconcile_period
from testing import factories
from zev.models import AllocationMode, MeteringPointType, ZevType

DAY = date(2026, 1, 1)
QUARTER = timedelta(minutes=15)


class BalanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.zev = factories.ZevFactory(zev_type=ZevType.ZEV)
        cls.load = factories.MeteringPointFactory(zev=cls.zev)
        cls.pv = factories.MeteringPointFactory(zev=cls.zev, meter_type=MeteringPointType.PRODUCTION)
        cls.grid = BoundaryMeter.objects.create(zev=cls.zev, meter_id="GRID")
        cls.start = period_window(DAY, DAY)[0]

    def fill(self, day=DAY, *, consumption=10, production=6, incoming=4, outgoing=0):
        """One nonzero interval, explicit zeroes in every other slot."""
        start, end = period_window(day, day)
        stamps = [start + i * QUARTER for i in range((end - start) // QUARTER)]
        for point, direction, value in ((self.load, "in", consumption), (self.pv, "out", production)):
            MeterReading.objects.bulk_create([
                MeterReading(metering_point=point, direction=direction, timestamp=t, energy_kwh=value if t == start else 0)
                for t in stamps
            ])
        batch = uuid.uuid4()
        BoundaryReading.objects.bulk_create([
            BoundaryReading(
                meter=self.grid, timestamp=t, import_kwh=incoming if t == start else 0,
                export_kwh=outgoing if t == start else 0, quality="W", filename="grid.csv", batch_id=batch,
            )
            for t in stamps
        ])

    def total(self):
        return reconcile_period(self.zev, DAY, DAY)["total"]

    def test_balance_and_correction_both_directions(self):
        self.fill()
        self.assertEqual(Decimal(self.total()["residual_kwh"]), 0)
        grid = BoundaryReading.objects.filter(timestamp=self.start)
        grid.update(import_kwh=6, quality="E")
        total = self.total()
        self.assertEqual(Decimal(total["residual_kwh"]), 2)
        self.assertEqual(round(Decimal(total["deviation_pct"]), 2), Decimal("33.33"))
        self.assertTrue(total["warning"])
        self.assertEqual(total["estimated"], 1)
        MeterReading.objects.filter(metering_point=self.load, timestamp=self.start).update(energy_kwh=2)
        grid.update(import_kwh=0, export_kwh=5)
        self.assertEqual(Decimal(self.total()["residual_kwh"]), -1)

    def test_threshold_uses_gross_throughput_and_full_precision(self):
        self.fill(consumption=6, production=6, incoming=51, outgoing=49)
        total = self.total()
        self.assertEqual(Decimal(total["deviation_pct"]), 2)
        self.assertFalse(total["warning"])
        BoundaryReading.objects.filter(timestamp=self.start).update(import_kwh=Decimal("51.0001"))
        self.assertTrue(self.total()["warning"])

    def test_statement_totals_are_independent_of_grid_coverage_but_require_every_internal_slot(self):
        self.fill()
        BoundaryReading.objects.all().delete()
        result = reconcile_period(self.zev, DAY, DAY)
        self.assertEqual(result["days"][0]["first_grid_gap"], self.start.isoformat())
        self.assertIsNone(result["total"]["consumption_kwh"])
        self.assertEqual(Decimal(result["internal"]["consumption_kwh"]), 10)
        self.assertEqual(Decimal(result["internal"]["production_kwh"]), 6)
        MeterReading.objects.filter(timestamp=self.start).delete()
        self.assertIsNone(reconcile_period(self.zev, DAY, DAY)["internal"])

    def test_warning_needs_both_more_than_two_percent_and_more_than_one_kwh(self):
        self.fill()
        for incoming, warns in (("5", False), ("5.0001", True), ("3", False), ("2.9999", True)):
            BoundaryReading.objects.filter(timestamp=self.start).update(import_kwh=Decimal(incoming))
            result = reconcile_period(self.zev, DAY, DAY)
            self.assertEqual(result["total"]["warning"], warns, incoming)
            self.assertEqual(result["days"][0]["warning"], warns, incoming)
        self.assertEqual((result["threshold_pct"], result["minimum_kwh"]), ("2", "1"))

    def test_no_flow_has_no_rate_and_only_unexplained_energy_warns(self):
        self.fill(incoming=0)
        total = self.total()
        self.assertIsNone(total["deviation_pct"])
        self.assertTrue(total["warning"])
        MeterReading.objects.filter(timestamp=self.start, direction="in").update(energy_kwh=6)
        self.assertFalse(self.total()["warning"])

    def test_missing_values_never_become_zeroes_or_trigger_a_period_warning(self):
        self.fill(incoming=8)
        BoundaryReading.objects.filter(timestamp=self.start + QUARTER).delete()
        MeterReading.objects.filter(direction="out", timestamp=self.start + 2 * QUARTER).delete()
        QuarantinedReading.objects.create(
            metering_point=self.pv, timestamp=self.start + 2 * QUARTER, direction="out", energy_kwh=99,
        )
        total = self.total()
        self.assertEqual((total["matched"], total["missing_internal"], total["missing_boundary"]), (94, 1, 1))
        self.assertEqual(Decimal(total["residual_kwh"]), 4)
        self.assertEqual(reconcile_period(self.zev, DAY, DAY)["days"][0]["missing_meter_ids"], [self.pv.meter_id])
        self.assertIsNone(total["deviation_pct"])
        self.assertFalse(total["warning"])
        BoundaryReading.objects.all().delete()
        self.assertIsNone(self.total()["residual_kwh"])

    def test_single_stream_can_pass_data_quality_but_a_paired_meter_needs_both_directions(self):
        from metering.analytics import compute_data_quality_status

        self.fill()
        point = factories.MeteringPointFactory(zev=self.zev, meter_type=MeteringPointType.BIDIRECTIONAL)
        MeterReading.objects.bulk_create([
            MeterReading(metering_point=point, direction="in" if i else "out",
                         timestamp=self.start + i * QUARTER, energy_kwh=1)
            for i in range(96)
        ])
        before = compute_data_quality_status([point], DAY, DAY)
        self.assertEqual(before[0]["data_completeness"], 100)
        report = reconcile_period(self.zev, DAY, DAY)
        self.assertEqual(report["total"]["matched"], 0)
        self.assertEqual(report["days"][0]["missing_directions"], {point.meter_id: ["IN", "OUT"]})
        MeterReading.objects.filter(metering_point=point, direction="out").update(direction="in")
        self.assertEqual(reconcile_period(self.zev, DAY, DAY)["days"][0]["missing_directions"],
                         {point.meter_id: ["OUT"]})
        ReconciliationProfile.objects.create(metering_point=point, signed=True)
        report = reconcile_period(self.zev, DAY, DAY)
        self.assertEqual(report["total"]["matched"], 96)
        self.assertEqual(report["days"][0]["missing_directions"], {})
        self.assertEqual(before, compute_data_quality_status([point], DAY, DAY))

    def test_counts_do_not_prove_alignment(self):
        self.fill()
        MeterReading.objects.filter(timestamp=self.start, direction="in").update(timestamp=self.start + timedelta(minutes=1))
        MeterReading.objects.filter(timestamp=self.start + QUARTER, direction="in").update(resolution="hourly")
        total = self.total()
        self.assertEqual((total["invalid"], total["matched"]), (2, 94))
        self.assertIsNone(reconcile_period(self.zev, DAY, DAY)["internal"])
        day = reconcile_period(self.zev, DAY, DAY)["days"][0]
        self.assertEqual(day["invalid_meter_ids"], [self.load.meter_id])
        self.assertEqual(day["missing_meter_ids"], [])

    def test_dst_calendar_and_query_count(self):
        for day, count in ((date(2026, 3, 29), 92), (date(2026, 10, 25), 100)):
            self.fill(day)
            with self.assertNumQueries(3):
                result = reconcile_period(self.zev, day, day)
            self.assertEqual(result["days"][0]["date"], day.isoformat())
            self.assertEqual((result["total"]["matched"], result["total"]["expected"]), (count, count))

    def test_day_errors_cannot_disappear_in_period_net(self):
        tomorrow = DAY + timedelta(days=1)
        self.fill(incoming=6)
        self.fill(tomorrow, incoming=2)
        result = reconcile_period(self.zev, DAY, tomorrow)
        self.assertEqual([Decimal(day["residual_kwh"]) for day in result["days"]], [2, -2])
        self.assertTrue(all(day["warning"] for day in result["days"]))
        self.assertEqual(Decimal(result["total"]["absolute_residual_kwh"]), 4)
        self.assertEqual(Decimal(result["total"]["residual_kwh"]), 0)
        self.assertFalse(result["total"]["warning"])

    def test_signed_net_and_community_load_count_once_regardless_of_assignment(self):
        self.fill()
        self.load.is_active = False
        self.load.save()
        holder = factories.ParticipantFactory(zev=self.zev)
        factories.ParticipantFactory(zev=self.zev, allocation_weight=3)
        self.load.assignments.create(participant=holder, allocation_mode=AllocationMode.COMMUNITY, valid_from=DAY)
        point = factories.MeteringPointFactory(
            zev=self.zev, meter_type=MeteringPointType.BIDIRECTIONAL, has_behind_meter_generation=True,
        )
        MeterReading.objects.create(metering_point=point, direction="out", timestamp=self.start, energy_kwh=2)
        MeterReading.objects.create(metering_point=point, direction="in", timestamp=self.start + QUARTER, energy_kwh=1)
        self.assertEqual(self.total()["matched"], 0)
        ReconciliationProfile.objects.create(metering_point=point, signed=True)
        total = self.total()
        self.assertEqual(total["matched"], 2)
        self.assertEqual((Decimal(total["consumption_kwh"]), Decimal(total["production_kwh"])), (11, 8))
        self.assertEqual(Decimal(total["residual_kwh"]), 1)
        MeterReading.objects.create(metering_point=point, direction="in", timestamp=self.start, energy_kwh=0)
        self.assertEqual(self.total()["invalid"], 1)
        ReconciliationProfile.objects.filter(metering_point=point).update(signed=False)
        self.assertEqual(self.total()["matched"], 1)

    def test_service_dates_cover_replacements_without_assuming_occupancy(self):
        tomorrow = DAY + timedelta(days=1)
        self.fill()
        ReconciliationProfile.objects.create(metering_point=self.load, valid_to=DAY)
        self.load = factories.MeteringPointFactory(zev=self.zev)
        ReconciliationProfile.objects.create(metering_point=self.load, valid_from=tomorrow)
        self.fill(tomorrow)
        result = reconcile_period(self.zev, DAY, tomorrow)
        self.assertEqual(result["total"]["matched"], 192)
        MeterReading.objects.create(metering_point=self.load, direction="in", timestamp=self.start, energy_kwh=9)
        self.assertEqual(self.total()["invalid"], 1)
