"""Historical load shifting, through the participant boundary and ordinary pricing."""

import json
from datetime import date, time, timedelta
from decimal import Decimal
from io import StringIO
from uuid import uuid4

from django.contrib.auth.models import AnonymousUser
from django.core.management import CommandError, call_command
from django.db import connection
from django.http import Http404
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from allocation.errors import AllocationError
from allocation.validity import DateWindow, civil_date, period_start_dt, period_window, wall_clock
from invoices.engine import generate_invoice
from invoices.replay import consumption_replay
from invoices.test_dynamic_pricing import dynamic_tariff, make_source, store
from invoices.test_engine_pricing import _ht_nt_tariff
from metering.load_shifting import QUARTER, _shift, compare_windows, simulate_load_shift
from metering.models import MeterReading, SupplementaryReading, SupplementarySource
from metering.savings import consumption_meter_counts, replay_participant
from metering.supplementary.testing import SupplementaryApiTestCase
from tariffs.models import PeriodType
from testing import factories
from zev.models import AllocationMode, MeteringPointType, ZevAccessGrant, ZevAccessRole

START = date(2026, 1, 1)
END = date(2026, 1, 28)
DAYS = list(DateWindow(START, END).days())


def quarter(day, hour):
    # The example moves 20:15 to 13:15 or 22:15, even on a clock-change Sunday.
    return period_start_dt(day + timedelta(days=1)) - timedelta(hours=24 - hour) + QUARTER


def profile(point, start=START, end=END, *, hourly_load=None):
    ts, stop = period_window(start, end)
    rows = []
    while ts < stop:
        local = wall_clock(ts)
        load = (hourly_load or {20: 1}).get(local.hour, 0) if local.minute == 15 else 0
        rows.append(MeterReading(metering_point=point, timestamp=ts, energy_kwh=load))
        ts += QUARTER
    MeterReading.objects.bulk_create(rows)


class LoadShiftingTests(SupplementaryApiTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.grid = factories.flat_tariff(cls.zev, energy_type="grid", price="0.30")
        cls.local = factories.flat_tariff(cls.zev, energy_type="local", price="0.10")
        profile(cls.point)

    def solar(self, days=DAYS, *, hour=13, kwh=1):
        point = factories.MeteringPointFactory(zev=self.zev, meter_type=MeteringPointType.PRODUCTION)
        MeterReading.objects.bulk_create([
            MeterReading(metering_point=point, timestamp=quarter(day, hour), energy_kwh=kwh, direction="out")
            for day in days
        ])

    def simulate(self, **options):
        params = dict(user=self.holder_user, zev_id=self.zev.pk, participant_id=self.holder.pk,
                      date_from=START, date_to=END)
        return simulate_load_shift(**{**params, **options})

    def test_only_own_live_link_in_enabled_community_even_with_management_rights(self):
        for account in (None, AnonymousUser(), self.manager, self.admin, self.viewer, self.stranger, self.other_user):
            with self.assertRaises(Http404):
                self.simulate(user=account)
        ZevAccessGrant.objects.create(zev=self.zev, user=self.holder_user, role=ZevAccessRole.MANAGER)
        for foreign in ({"participant_id": self.other.pk}, {"zev_id": uuid4()}):
            with self.assertRaises(Http404):
                self.simulate(**foreign)
        self.assertEqual(self.simulate()["unavailable"], "no_tested_move_saves")
        self.zev.disabled_at = timezone.now()
        self.zev.save()
        with self.assertRaises(Http404):
            self.simulate()
        self.zev.disabled_at = None
        self.zev.save()
        self.holder.valid_to = civil_date(timezone.now()) - timedelta(days=1)
        self.holder.save()
        with self.assertRaises(Http404):
            self.simulate()

    def test_replay_rejects_anonymous_and_inactive_accounts_before_either_lookup(self):
        self.manager.is_active = False
        self.holder_user.is_active = False
        with self.assertNumQueries(0):
            for user in (AnonymousUser(), self.manager, self.holder_user):
                for managed in (False, True):
                    with self.assertRaises(Http404):
                        replay_participant(user, self.zev.pk, self.holder.pk, managed=managed)

    def test_share_and_closed_period_bounds(self):
        today = civil_date(timezone.now())
        for invalid in (
            {"share_pct": 0}, {"share_pct": -1}, {"share_pct": 26}, {"share_pct": "2.5"},
            {"date_from": END, "date_to": START}, {"date_from": today, "date_to": today},
            {"date_from": date(2024, 1, 1)}, {"participant_id": "bad"},
        ):
            with self.assertRaises(ValidationError):
                self.simulate(**invalid)
        self.assertEqual(self.simulate(date_from=date(2024, 12, 31), date_to=date(2025, 1, 30))["unavailable"],
                         "outside_participation")
        MeterReading.objects.filter(metering_point=self.point, timestamp=period_start_dt(START)).update(resolution="hourly")
        with self.assertNumQueries(1):  # Scope check only. Do not load the mixed-resolution pool.
            self.assertEqual(self.simulate(date_to=DAYS[19]), {"unavailable": "insufficient_weeks"})

    def test_both_pool_denominators_change_without_mutating_the_replay(self):
        peer = factories.assignment_for(self.other).metering_point
        profile(peer, hourly_load={13: 1, 20: 1})
        self.solar()
        self.solar(hour=20, kwh="0.8")
        month = consumption_replay(self.holder, START, END)[START]
        source, target = quarter(START, 20), quarter(START, 13)
        moved = _shift(month, {source: target}, Decimal("0.25"))
        self.assertEqual((month.consumption[source], month.consumption[target]), (2, 1))
        self.assertEqual((moved.consumption[source], moved.consumption[target]), (Decimal("1.75"), Decimal("1.25")))
        self.assertIs(moved.production, month.production)
        self.assertEqual(sum(r.energy_kwh for r in moved.readings), 28)
        self.assertEqual(sum(r.energy_kwh for r in month.readings if r.timestamp == source), 1)
        result = self.simulate()
        self.assertEqual(result["actual"]["total_chf"], month.price().totals.total_chf)
        # Each day, .8 * 1/2 becomes .8 * .75/1.75, plus 1 * .25/1.25 at midday.
        self.assertEqual(result["actual"]["local_kwh"], Decimal("11.2"))
        self.assertEqual(result["shifted"]["local_kwh"], Decimal("15.2"))
        self.assertEqual(result["saved_chf"], Decimal("0.80"))
        self.assertEqual(result["hourly_profile"][13]["surplus_pct"], 0)
        self.assertEqual(result["moved_kwh"], 7)
        for scenario in ("actual", "shifted"):
            self.assertEqual(result[scenario]["grid_kwh"] + result[scenario]["local_kwh"], 28)

    def test_shift_preserves_distinct_meters_even_in_different_row_orders(self):
        extra = factories.assignment_for(self.holder)
        profile(extra.metering_point, hourly_load={13: 1, 20: 2})
        month = consumption_replay(self.holder, START, END)[START]
        source, target = quarter(START, 20), quarter(START, 13)
        # Reverse meter order at one end. Timestamp ordering alone cannot pair the meters.
        month.readings.sort(key=lambda row: (row.timestamp, row.assignment_id == extra.pk))
        a, b = [i for i, row in enumerate(month.readings) if row.timestamp == target]
        month.readings[a], month.readings[b] = month.readings[b], month.readings[a]
        moved = _shift(month, {source: target}, Decimal("0.25"))
        self.assertEqual(len(moved.readings), len(month.readings))
        self.assertEqual({r.assignment_id: r.energy_kwh for r in moved.readings if r.timestamp == target}, {
            self.assignment.pk: Decimal("0.25"), extra.pk: Decimal("1.50"),
        })
        self.assertEqual(moved.consumption[target], Decimal("1.75"))

    def test_replay_with_missing_pool_demand_fails_closed(self):
        months = consumption_replay(self.holder, START, END)
        del months[START].consumption[quarter(START, 20)]
        counts = consumption_meter_counts(self.holder, START, END)
        with self.assertRaises(AllocationError):
            compare_windows(months, counts, START, END, 25)

    def test_weighted_shared_load_is_repriced_but_never_moved(self):
        self.other.allocation_weight = Decimal(3)
        self.other.save()
        common = factories.assignment_for(self.other)
        common.allocation_mode = AllocationMode.COMMUNITY
        common.save()
        profile(common.metering_point, hourly_load={13: 1, 20: 2})
        self.solar()
        result = self.simulate()
        self.assertTrue(result["includes_shared"])
        self.assertEqual(result["source_kwh"], 28)
        self.assertEqual(result["moved_kwh"], 7)
        self.assertEqual(result["actual"]["local_kwh"], 7)
        self.assertEqual(result["shifted"]["local_kwh"], Decimal("11.2"))
        self.assertEqual(result["shifted"]["grid_kwh"], Decimal("37.8"))
        # 1 personal kWh at 20:15, zero in the other three quarters of each hour.
        self.assertEqual(result["hourly_profile"][20]["mean_personal_kwh_per_quarter"], Decimal("0.25"))
        self.assignment.delete()
        self.assertEqual(self.simulate(), {"unavailable": "no_personal_readings"})

    def test_meter_handover_excludes_next_holder_and_never_exposes_peer_usage(self):
        self.assignment.valid_to = DAYS[-2]
        self.assignment.save()
        factories.MeteringPointAssignmentFactory(metering_point=self.point, participant=self.other, valid_from=END)
        self.solar()
        before = self.simulate()
        self.assertEqual(before["source_kwh"], 27)
        MeterReading.objects.filter(metering_point=self.point, timestamp=quarter(END, 20)).update(energy_kwh=999)
        peer = factories.assignment_for(self.other).metering_point
        MeterReading.objects.create(metering_point=peer, timestamp=quarter(START, 20), energy_kwh=1234)
        self.assertEqual(self.simulate(), before)
        self.assertEqual(set(before["hourly_profile"][20]), {
            "hour", "quarters", "mean_personal_kwh_per_quarter", "surplus_pct",
        })

    def test_read_only_even_with_invoice_and_private_history(self):
        self.solar()
        invoice = generate_invoice(self.holder, START, END)
        before = self.simulate()
        self.assertTrue(before["behind_meter"])
        ts = quarter(START, 20)
        source = SupplementarySource.objects.create(
            metering_point=self.point, participant=self.holder, provider="push", covers_from=ts, synced_through=ts + QUARTER,
        )
        SupplementaryReading.objects.create(
            source=source, metering_point=self.point, timestamp=ts, consumption_kwh=999, production_kwh=999,
            import_kwh=0, export_kwh=0,
        )

        def read_only(execute, sql, params, many, context):
            self.assertTrue(sql.lstrip().upper().startswith("SELECT"), sql)
            self.assertNotIn("supplementary", sql.lower())
            return execute(sql, params, many, context)

        with connection.execute_wrapper(read_only):
            self.assertEqual(self.simulate(), before)
        self.assertEqual(before["actual"]["total_chf"], invoice.total_chf)
        self.assertEqual(self.holder.invoices.get().pk, invoice.pk)

    def test_time_of_use_alone_can_save_without_more_local_energy(self):
        self.grid.delete()
        _ht_nt_tariff(self.zev)
        result = self.simulate(share_pct=10)
        self.assertEqual(result["source"], {"from": "20:00", "to": "22:00"})
        self.assertEqual(result["target"], {"from": "22:00", "to": "24:00"})
        self.assertEqual(result["moved_kwh"], Decimal("2.8"))
        self.assertEqual(result["delta_local_kwh"], 0)
        self.assertEqual(result["saved_chf"], Decimal("0.56"))
        self.assertTrue(all(row["surplus_pct"] == 0 for row in result["hourly_profile"]))

    def test_weekday_grid_band_ending_at_twenty_adds_an_earlier_move(self):
        self.grid.periods.all().delete()
        for start, end in ((7, 13), (16, 20)):
            self.grid.periods.create(
                period_type=PeriodType.HIGH, price_chf_per_kwh="0.30", weekdays="0,1,2,3,4",
                time_from=time(start), time_to=time(end),
            )
        self.grid.periods.create(period_type=PeriodType.LOW, price_chf_per_kwh="0.10")
        MeterReading.objects.filter(
            metering_point=self.point, timestamp__in=[quarter(day, 18) for day in DAYS],
        ).update(energy_kwh=1)
        result = self.simulate()
        self.assertEqual(result["source"], {"from": "18:00", "to": "20:00"})
        self.assertEqual(result["target"], {"from": "20:00", "to": "22:00"})
        self.assertEqual(result["moved_kwh"], 7)
        self.assertEqual(result["saved_chf"], Decimal("1.00"))  # 20 weekdays × 0.25 kWh × CHF 0.20
        self.assertEqual(result["saving_weeks"], 4)

    def test_larger_morning_saving_wins_and_all_local_gives_no_benefit(self):
        profile(factories.assignment_for(self.holder).metering_point, hourly_load={7: 2})
        self.solar()
        self.solar(hour=11)
        result = self.simulate()
        self.assertEqual(result["source"], {"from": "07:00", "to": "09:00"})
        self.assertEqual(result["target"], {"from": "11:00", "to": "13:00"})
        self.assertEqual(result["saved_chf"], Decimal("2.80"))
        for hour in (7, 20, 22):
            self.solar(hour=hour, kwh=2)
        self.assertEqual(self.simulate()["unavailable"], "no_tested_move_saves")

    def test_percentage_uses_destination_grid_band_and_explicit_zero(self):
        self.grid.delete()
        self.local.delete()
        _ht_nt_tariff(self.zev)
        tariff = factories.percentage_tariff(self.zev, percentage="50")
        self.solar(hour=22)
        self.assertEqual(self.simulate()["saved_chf"], Decimal("1.75"))
        tariff.periods.update(percentage=0)
        self.assertEqual(self.simulate()["saved_chf"], Decimal("2.10"))
        tariff.delete()
        self.assertEqual(self.simulate(), {"unavailable": "tariff"})

    def test_dynamic_gaps_at_baseline_and_new_purchase_are_not_free_energy(self):
        self.grid.delete()
        source = make_source()
        dynamic_tariff(self.zev, source)
        self.assertEqual(self.simulate(), {"unavailable": "tariff"})
        for day in DAYS:
            store(source, quarter(day, 20), "0.40")
            store(source, quarter(day, 22), "0.30")
            if day != END:
                store(source, quarter(day, 13), "0.10")
        self.assertEqual(self.simulate(), {"unavailable": "tariff"})
        store(source, quarter(END, 13), "0.10")
        self.assertEqual(self.simulate()["saved_chf"], Decimal("2.10"))
        source.points.filter(valid_from=quarter(END, 22)).delete()
        self.assertEqual(self.simulate(), {"unavailable": "tariff"})

    def test_fully_local_destination_needs_no_dynamic_grid_price(self):
        self.grid.delete()
        source = make_source()
        dynamic_tariff(self.zev, source)
        MeterReading.objects.filter(metering_point=self.point).delete()
        profile(self.point, hourly_load={18: 4, 11: 2})
        self.solar(hour=11, kwh=3)
        for day in DAYS:
            store(source, quarter(day, 18), "0.30")

        # A single 3 kWh reading is fully local. A separate 1 kWh row
        # would leave a positive 1 - 3 * (1 / 3) grid remainder.
        result = self.simulate()
        self.assertEqual(result["actual"]["total_chf"], Decimal("39.20"))
        self.assertEqual(result["shifted"]["total_chf"], Decimal("33.60"))
        self.assertEqual(result["saved_chf"], Decimal("5.60"))
        self.assertEqual(result["delta_local_kwh"], 28)
        MeterReading.objects.filter(direction="out", timestamp=quarter(END, 11)).update(energy_kwh="2.9")
        self.assertEqual(self.simulate(), {"unavailable": "tariff"})

    def test_no_saving_and_one_holiday_week_are_withheld(self):
        self.assertEqual(self.simulate()["unavailable"], "no_tested_move_saves")
        self.solar(DAYS[4:11])
        result = self.simulate()
        self.assertEqual(result["unavailable"], "unstable")
        self.assertNotIn("target", result)
        self.assertNotIn("saved_chf", result)
        self.solar(DAYS[14:21])
        self.assertEqual(self.simulate()["saving_weeks"], 3)
        six_weeks = END + timedelta(days=14)
        profile(self.point, END + timedelta(days=1), six_weeks)
        self.assertEqual(self.simulate(date_to=six_weeks)["unavailable"], "unstable")
        self.local.periods.update(price_chf_per_kwh="0.50")
        self.assertEqual(self.simulate()["unavailable"], "no_tested_move_saves")

    @override_settings(SUPPLEMENTARY_MIN_COVERAGE=0.90)
    def test_coverage_floor_counts_all_assigned_meters_and_accepts_exactly_95_percent(self):
        self.solar()
        extra = factories.assignment_for(self.holder).metering_point
        profile(extra, hourly_load={0: 1})
        readings = MeterReading.objects.filter(metering_point=extra)
        # 25 days = 2400 quarters. Lose 120 away from the candidate windows.
        readings.filter(timestamp__in=[period_start_dt(day) + i * QUARTER for day in DAYS[:5] for i in range(24)]).delete()
        result = self.simulate(date_to=DAYS[24])
        self.assertEqual(result["coverage_pct"], 95)
        self.assertIsNone(result["unavailable"])
        with self.settings(SUPPLEMENTARY_MIN_COVERAGE=0.97):
            self.assertEqual(self.simulate(date_to=DAYS[24])["unavailable"], "low_coverage")
        readings.filter(timestamp=period_start_dt(DAYS[5])).delete()
        self.assertEqual(self.simulate(date_to=DAYS[24])["unavailable"], "low_coverage")

    def test_missing_targets_are_never_filled_and_require_window_coverage(self):
        self.solar()
        readings = MeterReading.objects.filter(metering_point=self.point)
        readings.filter(timestamp=quarter(START, 13)).delete()
        self.assertEqual(self.simulate()["source_kwh"], 27)
        readings.filter(timestamp__in=[quarter(day, 13) for day in DAYS]).delete()
        result = self.simulate()
        self.assertGreater(result["coverage_pct"], 95)
        self.assertEqual(result["unavailable"], "low_window_coverage")

    def test_ties_keep_first_move_and_missing_pairs_allow_later_winner(self):
        self.solar()
        self.solar(hour=22)
        self.assertEqual(self.simulate()["target"]["from"], "11:00")
        MeterReading.objects.filter(
            metering_point=self.point, timestamp__in=[quarter(day, 13) for day in DAYS],
        ).delete()
        self.assertEqual(self.simulate()["target"]["from"], "22:00")

    def test_hour_without_observations_has_no_estimated_values(self):
        self.solar()
        MeterReading.objects.filter(
            metering_point=self.point, timestamp__in=[period_start_dt(day) + i * QUARTER for day in DAYS for i in range(4)],
        ).delete()
        self.assertEqual(self.simulate()["hourly_profile"][0], {
            "hour": 0, "quarters": 0, "mean_personal_kwh_per_quarter": None, "surplus_pct": None,
        })

    def test_mixed_coarse_and_off_grid_readings_are_rejected(self):
        readings = MeterReading.objects.filter(metering_point=self.point)
        readings.filter(timestamp=period_start_dt(START)).update(resolution="hourly")
        self.assertEqual(self.simulate(), {"unavailable": "allocation"})
        readings.update(resolution="hourly")
        self.assertEqual(self.simulate(), {"unavailable": "quarter_hour_required"})
        readings.update(resolution="15min")
        readings.filter(timestamp=period_start_dt(START)).update(timestamp=period_start_dt(START) + timedelta(minutes=1))
        self.assertEqual(self.simulate(), {"unavailable": "quarter_hour_required"})

    def test_swiss_dst_counts_real_quarters_and_keeps_daily_pairs_across_months(self):
        for start, hours in ((date(2026, 3, 12), 27), (date(2026, 10, 12), 29)):
            end = start + timedelta(days=27)
            profile(self.point, start, end)
            self.solar(DateWindow(start, end).days())
            result = self.simulate(date_from=start, date_to=end)
            self.assertEqual(result["coverage_pct"], 100)
            self.assertEqual(result["hourly_profile"][2]["quarters"], hours * 4)
            self.assertEqual(result["hourly_profile"][13]["surplus_pct"], 25)
            self.assertEqual(result["delta_local_kwh"], 7)
            self.assertEqual(result["saving_weeks"], 4)


class SyntheticDemoTests(SimpleTestCase):
    def test_example_runs_without_database_access(self):
        output = StringIO()
        call_command("demo_load_shifting", stdout=output)
        result = json.loads(output.getvalue())
        self.assertTrue(result["synthetic"])
        self.assertEqual(result["share_pct"], 25)
        self.assertEqual(result["source"]["from"], "18:00")
        self.assertEqual(result["target"]["from"], "11:00")
        for value in (result["source_kwh"], result["moved_kwh"], result["saved_chf"], result["delta_local_kwh"],
                      *result["actual"].values(), *result["shifted"].values()):
            self.assertIsInstance(value, str)
        self.assertEqual(Decimal(result["source_kwh"]), Decimal("89.6"))
        self.assertEqual(Decimal(result["moved_kwh"]), Decimal("22.4"))
        self.assertEqual(Decimal(result["actual"]["total_chf"]), 56)
        self.assertEqual(Decimal(result["shifted"]["total_chf"]), Decimal("51.52"))
        self.assertEqual(Decimal(result["saved_chf"]), Decimal("4.48"))
        self.assertEqual(Decimal(result["delta_local_kwh"]), Decimal("22.4"))
        self.assertEqual(len(result["hourly_profile"]), 24)

    def test_example_accepts_ten_percent_and_rejects_out_of_bounds(self):
        output = StringIO()
        call_command("demo_load_shifting", "--share-pct", "10", stdout=output)
        result = json.loads(output.getvalue())
        self.assertEqual(result["share_pct"], 10)
        self.assertEqual(Decimal(result["moved_kwh"]), Decimal("8.96"))
        for value in ("0", "26"):
            with self.assertRaises(CommandError):
                call_command("demo_load_shifting", "--share-pct", value)
