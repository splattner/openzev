"""Coverage for the annual ZEV report endpoint (docs/specs/2026-09-annual-zev-report.md).

The fixture is small enough to check by hand. In June 2026 the producer's
10 kWh at noon meet 4 kWh of consumption (4 used locally, 6 exported) and the
evening's 6 kWh come from the grid: 40 % self-consumption, 40 % self-sufficiency.
June 2025 has 10 kWh produced against 5 consumed at the same instant: 50 % and
100 %.
"""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from uuid import UUID

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from allocation.errors import InvalidAllocationInputError
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from testing.helpers import authenticate as auth, make_user
from tariffs.models import TariffCategory
from zev.models import (
    AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType,
    Participant, PartyKind, ZevAccessGrant, ZevAccessRole,
)

from .annual_invoices import annual_invoices
from .annual_report import build_annual_report, compute_producer_uplift
from .annual_statement import compute_savings
from .annual_statement_export import AnnualStatementRenderError, build_annual_statements_zip
from .models import InvoiceItem, InvoiceStatus
from .test_helpers import make_invoice, make_participant, make_zev

ANNUAL_REPORT = "/api/v1/invoices/invoices/annual-report/"
ZURICH = ZoneInfo("Europe/Zurich")


class AnnualReportTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = make_user("ar_admin", UserRole.ADMIN)
        self.owner = make_user("ar_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Annual ZEV")
        self.puser = make_user("ar_participant", UserRole.USER)

        self.producer = make_participant(self.zev, user=self.owner, first="Paul", last="Produzent")
        self.consumer = make_participant(self.zev, user=self.puser, first="Pia", last="Muster")
        for participant in (self.producer, self.consumer):
            participant.valid_from = date(2025, 1, 1)
            participant.save(update_fields=["valid_from"])

        self.consumption_mp = self._metering_point("CH-AR-CONS", MeteringPointType.CONSUMPTION, self.consumer)
        self.production_mp = self._metering_point("CH-AR-PROD", MeteringPointType.PRODUCTION, self.producer)

        self._reading(self.production_mp, datetime(2026, 6, 15, 12, 0, tzinfo=ZURICH), "10", ReadingDirection.OUT)
        self._reading(self.consumption_mp, datetime(2026, 6, 15, 12, 0, tzinfo=ZURICH), "4", ReadingDirection.IN)
        self._reading(self.consumption_mp, datetime(2026, 6, 15, 22, 0, tzinfo=ZURICH), "6", ReadingDirection.IN)

        self.other_owner = make_user("ar_other_owner", UserRole.USER)
        self.other_zev = make_zev(self.other_owner, "Other ZEV")

    def _metering_point(self, meter_id, meter_type, participant):
        mp = MeteringPoint.objects.create(zev=self.zev, meter_id=meter_id, meter_type=meter_type)
        MeteringPointAssignment.objects.create(metering_point=mp, participant=participant, valid_from=date(2025, 1, 1))
        return mp

    def _reading(self, mp, ts, kwh, direction):
        MeterReading.objects.create(
            metering_point=mp,
            timestamp=ts,
            energy_kwh=Decimal(kwh),
            direction=direction,
            resolution=ReadingResolution.FIFTEEN_MIN,
        )

    def _invoice(self, participant, period, local, grid, inv_status=InvoiceStatus.SENT):
        """An invoice with one local and one grid energy item: ``(kWh, CHF)`` each."""
        invoice = make_invoice(self.zev, participant, inv_status=inv_status, period=period)
        invoice.total_local_kwh = Decimal(local[0])
        invoice.total_grid_kwh = Decimal(grid[0])
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])
        for item_type, (kwh, chf) in (
            (InvoiceItem.ItemType.LOCAL_ENERGY, local),
            (InvoiceItem.ItemType.GRID_ENERGY, grid),
        ):
            InvoiceItem.objects.create(
                invoice=invoice,
                item_type=item_type,
                tariff_category=TariffCategory.ENERGY,
                description=str(item_type),
                quantity_kwh=Decimal(kwh),
                unit="kWh",
                unit_price_chf=Decimal(chf) / Decimal(kwh),
                total_chf=Decimal(chf),
            )
        return invoice

    def _get(self, user, **params):
        auth(self.client, user)
        return self.client.get(ANNUAL_REPORT, params)

    def _report(self, year=2026):
        resp = self._get(self.owner, year=year, zev_id=str(self.zev.pk))
        self.assertEqual(resp.status_code, 200)
        return resp.data


class AnnualReportContentTests(AnnualReportTestCase):
    def test_community_shares_follow_participant_weights(self):
        self.consumption_mp.assignments.update(allocation_mode=AllocationMode.COMMUNITY)
        self.consumer.allocation_weight = Decimal("3")
        self.consumer.save(update_fields=["allocation_weight"])
        self._reading(self.consumption_mp, datetime(2026, 6, 16, 12, tzinfo=ZURICH), "8", ReadingDirection.IN)

        report = self._report()
        rows = {row["participant_id"]: row for row in report["participants"]}
        self.assertEqual(rows[str(self.consumer.pk)]["consumed_kwh"], 13.5)
        self.assertEqual(rows[str(self.producer.pk)]["consumed_kwh"], 4.5)

    def test_totals_carry_the_balance_and_both_rates(self):
        totals = self._report()["totals"]

        self.assertEqual(totals["produced_kwh"], 10.0)
        self.assertEqual(totals["consumed_kwh"], 10.0)
        self.assertEqual(totals["imported_kwh"], 6.0)
        self.assertEqual(totals["exported_kwh"], 6.0)
        self.assertEqual(totals["self_consumed_kwh"], 4.0)
        self.assertEqual(totals["self_consumption_rate"], 40.0)
        self.assertEqual(totals["self_sufficiency_rate"], 40.0)

    def test_months_are_always_twelve_with_null_rates_where_there_is_no_data(self):
        months = self._report()["months"]

        self.assertEqual([m["month"] for m in months], list(range(1, 13)))
        june = months[5]
        self.assertEqual(june["self_consumption_rate"], 40.0)
        self.assertEqual(june["self_sufficiency_rate"], 40.0)
        january = months[0]
        self.assertEqual(january["produced_kwh"], 0.0)
        self.assertIsNone(january["self_consumption_rate"])
        self.assertIsNone(january["self_sufficiency_rate"])

    def test_previous_year_supplies_the_comparison_rates(self):
        self._reading(self.production_mp, datetime(2025, 6, 15, 12, 0, tzinfo=ZURICH), "10", ReadingDirection.OUT)
        self._reading(self.consumption_mp, datetime(2025, 6, 15, 12, 0, tzinfo=ZURICH), "5", ReadingDirection.IN)

        report = self._report()

        june = report["months"][5]
        self.assertEqual(june["previous_self_consumption_rate"], 50.0)
        self.assertEqual(june["previous_self_sufficiency_rate"], 100.0)
        self.assertIsNone(report["months"][0]["previous_self_consumption_rate"])
        self.assertEqual(report["previous_totals"]["produced_kwh"], 10.0)
        self.assertEqual(report["previous_totals"]["self_consumption_rate"], 50.0)

    def test_previous_totals_are_null_without_previous_year_readings(self):
        report = self._report()

        self.assertIsNone(report["previous_totals"])
        self.assertTrue(all(m["previous_self_consumption_rate"] is None for m in report["months"]))

    def test_year_follows_swiss_civil_time(self):
        """New Year's midnight in Zurich is 23:00 UTC on 31 December: that
        reading belongs to January of the new year, the quarter hour before
        it to the old one (ADR 0026)."""
        self._reading(self.consumption_mp, datetime(2026, 1, 1, 0, 0, tzinfo=ZURICH), "3", ReadingDirection.IN)
        self._reading(self.consumption_mp, datetime(2025, 12, 31, 23, 45, tzinfo=ZURICH), "7", ReadingDirection.IN)

        report = self._report()

        self.assertEqual(report["months"][0]["consumed_kwh"], 3.0)
        self.assertEqual(report["totals"]["consumed_kwh"], 13.0)
        self.assertEqual(report["previous_totals"]["consumed_kwh"], 7.0)

    def test_participants_carry_their_split_and_rate(self):
        rows = {row["participant_id"]: row for row in self._report()["participants"]}

        consumer = rows[str(self.consumer.pk)]
        self.assertEqual(consumer["participant_name"], "Pia Muster")
        self.assertEqual(consumer["consumed_kwh"], 10.0)
        self.assertEqual(consumer["from_zev_kwh"], 4.0)
        self.assertEqual(consumer["from_grid_kwh"], 6.0)
        self.assertEqual(consumer["self_sufficiency_rate"], 40.0)
        producer = rows[str(self.producer.pk)]
        self.assertEqual(producer["produced_kwh"], 10.0)
        self.assertIsNone(producer["self_sufficiency_rate"])

    def test_organisation_names_with_and_without_a_contact(self):
        self.consumer.kind = PartyKind.ORGANISATION
        self.consumer.organisation_name = "Müller AG"
        self.consumer.save(update_fields=["kind", "organisation_name"])
        company = Participant.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Soleil SA",
            valid_from=date(2026, 1, 1),
        )
        self._invoice(company, (date(2026, 1, 1), date(2026, 1, 31)), ("1", "0.10"), ("1", "0.20"))

        names = {row["participant_id"]: row["participant_name"] for row in self._report()["participants"]}
        self.assertEqual(names[str(self.consumer.pk)], "Müller AG")
        self.assertEqual(names[str(company.pk)], "Soleil SA")

    def test_participant_from_another_zev_keeps_their_name(self):
        # Historical/direct-DB assignments may reference a participant outside
        # the ZEV; the report still resolves the name.
        outsider = make_participant(self.other_zev, first="Zoe", last="Fremd")
        mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-AR-CROSS", meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=outsider, valid_from=date(2026, 1, 1),
        )
        self._reading(mp, datetime(2026, 6, 15, 22, 0, tzinfo=ZURICH), "1", ReadingDirection.IN)

        rows = {row["participant_id"]: row for row in self._report()["participants"]}

        self.assertEqual(rows[str(outsider.pk)]["participant_name"], "Zoe Fremd")
        self.assertEqual(rows[str(outsider.pk)]["consumed_kwh"], 1.0)

    def test_net_metered_participant_has_null_rate_and_flag(self):
        """SPEC-2026-behind-the-meter-generation §5.4: a participant who
        personally holds a flagged (net/surplus-metered) meter loses their
        self-sufficiency rate, but their kWh and savings are unaffected, and
        the top-level flag reflects the flagged meter having readings."""
        flagged_mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-AR-BIDI", meter_type=MeteringPointType.BIDIRECTIONAL,
            has_behind_meter_generation=True,
        )
        MeteringPointAssignment.objects.create(
            metering_point=flagged_mp, participant=self.producer, valid_from=date(2025, 1, 1),
        )
        self._reading(flagged_mp, datetime(2026, 6, 15, 22, 0, tzinfo=ZURICH), "2", ReadingDirection.IN)

        report = self._report()
        self.assertTrue(report["has_behind_meter_generation"])

        rows = {row["participant_id"]: row for row in report["participants"]}
        producer = rows[str(self.producer.pk)]
        self.assertTrue(producer["has_behind_meter_generation"])
        self.assertIsNone(producer["self_sufficiency_rate"])
        self.assertEqual(producer["consumed_kwh"], 2.0)
        self.assertEqual(producer["produced_kwh"], 10.0)

        consumer = rows[str(self.consumer.pk)]
        self.assertFalse(consumer["has_behind_meter_generation"])
        self.assertEqual(consumer["self_sufficiency_rate"], 40.0)

    def test_totals_are_unchanged_by_the_flag(self):
        flagged_mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-AR-BIDI2", meter_type=MeteringPointType.BIDIRECTIONAL,
        )
        MeteringPointAssignment.objects.create(
            metering_point=flagged_mp, participant=self.producer, valid_from=date(2025, 1, 1),
        )
        self._reading(flagged_mp, datetime(2026, 6, 15, 22, 0, tzinfo=ZURICH), "2", ReadingDirection.IN)

        without_flag = self._report()["totals"]

        flagged_mp.has_behind_meter_generation = True
        flagged_mp.save(update_fields=["has_behind_meter_generation"])

        with_flag = self._report()["totals"]
        self.assertEqual(with_flag, without_flag)

    def test_participants_are_sorted_by_name(self):
        names = [row["participant_name"] for row in self._report()["participants"]]

        self.assertEqual(names, ["Paul Produzent", "Pia Muster"])

    def test_equal_names_are_sorted_by_participant_id(self):
        savings_only = Participant.objects.create(
            id=UUID(int=1), zev=self.zev, first_name="Pia", last_name="Muster",
            valid_from=date(2025, 1, 1),
        )
        self._invoice(savings_only, (date(2026, 1, 1), date(2026, 1, 31)), ("1", "0.10"), ("1", "0.20"))

        tied_ids = [
            row["participant_id"] for row in self._report()["participants"]
            if row["participant_name"] == "Pia Muster"
        ]
        self.assertEqual(tied_ids, [str(savings_only.pk), str(self.consumer.pk)])

    def test_savings_match_the_statement_for_the_same_invoices(self):
        invoice = self._invoice(self.consumer, (date(2026, 6, 1), date(2026, 6, 30)), ("4", "0.80"), ("6", "1.80"))

        report = self._report()

        consumer = next(r for r in report["participants"] if r["participant_id"] == str(self.consumer.pk))
        self.assertEqual(consumer["savings"], compute_savings([invoice]))
        # 4 kWh at the 30 Rp grid rate would have cost 1.20; billed locally at 0.80.
        self.assertEqual(consumer["savings"]["saved_chf"], "0.40")
        self.assertEqual(report["savings_total_chf"], "0.40")

    def test_inbox_statement_savings_exclude_unsent_bills(self):
        self._invoice(self.consumer, (date(2026, 6, 1), date(2026, 6, 30)), ("4", "0.80"), ("6", "1.80"))
        self._invoice(self.consumer, (date(2026, 7, 1), date(2026, 7, 31)), ("4", "0.80"), ("6", "1.80"),
                      inv_status=InvoiceStatus.APPROVED)

        sent, _ = annual_invoices(self.zev, 2026, self.consumer, sent_only=True)
        self.assertEqual(compute_savings(sent)["saved_chf"], "0.40")
        self.assertEqual(self._report()["savings_total_chf"], "0.80")

    def test_cross_year_bills_are_disclosed_in_both_years_without_allocating_money(self):
        crossing = date(2025, 12, 31), date(2026, 1, 1)
        self._invoice(self.consumer, crossing, ("4", "0.80"), ("6", "1.80"))
        self._producer_invoice(crossing, "200", "40.00", "16.00", InvoiceStatus.APPROVED)
        self._producer_invoice((date(2026, 6, 1), date(2026, 6, 30)), "10", "2.00", "1.00")
        other = make_participant(self.other_zev)
        make_invoice(self.other_zev, other, InvoiceStatus.SENT, crossing)
        for status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
            make_invoice(self.zev, make_participant(self.zev, first=status.label), status, crossing)

        for year in (2025, 2026):
            report = self._report(year)
            self.assertEqual(report["excluded_cross_year_invoices"], 2)
            self.assertIsNone(report["savings_total_chf"])
            self.assertEqual(report["uplift_total_chf"], "1.00" if year == 2026 else None)
        self.assertEqual(self._report(2027)["excluded_cross_year_invoices"], 0)

    def test_cancelled_invoices_and_other_years_do_not_count(self):
        self._invoice(self.consumer, (date(2026, 6, 1), date(2026, 6, 30)), ("4", "0.80"), ("6", "1.80"),
                      inv_status=InvoiceStatus.CANCELLED)
        self._invoice(self.consumer, (date(2025, 6, 1), date(2025, 6, 30)), ("4", "0.80"), ("6", "1.80"))

        report = self._report()

        self.assertTrue(all(row["savings"] is None for row in report["participants"]))
        self.assertIsNone(report["savings_total_chf"])

    def test_invoiced_participant_without_readings_keeps_a_row(self):
        late = make_participant(self.zev, first="Lara", last="Spaet")
        self._invoice(late, (date(2026, 3, 1), date(2026, 3, 31)), ("2", "0.40"), ("3", "0.90"))

        rows = {row["participant_id"]: row for row in self._report()["participants"]}

        self.assertEqual(rows[str(late.pk)]["consumed_kwh"], 0.0)
        self.assertEqual(rows[str(late.pk)]["savings"]["saved_chf"], "0.20")

    def _producer_invoice(self, period, sold, local_chf, feed_in_chf, inv_status=InvoiceStatus.SENT):
        """A producer invoice with the engine's stored local-sale figures."""
        invoice = make_invoice(self.zev, self.producer, inv_status=inv_status, period=period)
        invoice.total_local_sold_kwh = Decimal(sold)
        invoice.local_sale_chf = Decimal(local_chf)
        invoice.local_sale_feed_in_chf = None if feed_in_chf is None else Decimal(feed_in_chf)
        invoice.save(update_fields=["total_local_sold_kwh", "local_sale_chf", "local_sale_feed_in_chf"])
        return invoice

    def _producer_row(self, report):
        return next(r for r in report["participants"] if r["participant_id"] == str(self.producer.pk))

    def test_producer_uplift_is_local_revenue_minus_the_feed_in_benchmark(self):
        invoice = self._producer_invoice((date(2026, 6, 1), date(2026, 6, 30)), "200", "40.00", "16.00")

        report = self._report()

        uplift = self._producer_row(report)["uplift"]
        self.assertEqual(uplift, compute_producer_uplift([invoice]))
        self.assertEqual(uplift["local_sold_kwh"], "200.00")
        self.assertEqual(uplift["local_chf"], "40.00")
        self.assertEqual(uplift["local_rp"], "20.00")
        self.assertEqual(uplift["feed_in_chf"], "16.00")
        self.assertEqual(uplift["feed_in_rp"], "8.00")
        self.assertEqual(uplift["uplift_chf"], "24.00")
        self.assertEqual(report["uplift_total_chf"], "24.00")

    def test_producer_uplift_sums_the_years_invoices(self):
        self._producer_invoice((date(2026, 5, 1), date(2026, 5, 31)), "100", "20.00", "5.00")
        self._producer_invoice((date(2026, 6, 1), date(2026, 6, 30)), "100", "20.00", "11.00")

        uplift = self._producer_row(self._report())["uplift"]

        self.assertEqual(uplift["local_sold_kwh"], "200.00")
        self.assertEqual(uplift["feed_in_rp"], "8.00")
        self.assertEqual(uplift["uplift_chf"], "24.00")

    def test_a_negative_uplift_is_kept(self):
        # Selling below the feed-in tariff costs the producer money; the report says so.
        self._producer_invoice((date(2026, 6, 1), date(2026, 6, 30)), "100", "5.00", "9.00")

        report = self._report()

        self.assertEqual(self._producer_row(report)["uplift"]["uplift_chf"], "-4.00")
        self.assertEqual(report["uplift_total_chf"], "-4.00")

    def test_an_unknown_benchmark_on_any_invoice_leaves_the_year_without_uplift(self):
        # An invoice issued before the figures were stored, or one the engine
        # could not price: summing the others would compare different periods.
        self._producer_invoice((date(2026, 5, 1), date(2026, 5, 31)), "100", "20.00", None)
        self._producer_invoice((date(2026, 6, 1), date(2026, 6, 30)), "100", "20.00", "8.00")

        report = self._report()

        self.assertIsNone(self._producer_row(report)["uplift"])
        self.assertIsNone(report["uplift_total_chf"])

    def test_participants_without_local_sales_have_no_uplift(self):
        self._invoice(self.consumer, (date(2026, 6, 1), date(2026, 6, 30)), ("4", "0.80"), ("6", "1.80"))
        invoice = make_invoice(self.zev, self.consumer, period=(date(2026, 7, 1), date(2026, 7, 31)))
        invoice.local_sale_feed_in_chf = Decimal("0.00")
        invoice.save(update_fields=["local_sale_feed_in_chf"])

        report = self._report()

        consumer = next(r for r in report["participants"] if r["participant_id"] == str(self.consumer.pk))
        self.assertIsNone(consumer["uplift"])

    def test_uplift_ignores_cancelled_invoices_and_other_years(self):
        self._producer_invoice((date(2026, 6, 1), date(2026, 6, 30)), "100", "20.00", "8.00",
                               inv_status=InvoiceStatus.CANCELLED)
        self._producer_invoice((date(2025, 6, 1), date(2025, 6, 30)), "100", "20.00", "8.00")

        report = self._report()

        self.assertTrue(all(row["uplift"] is None for row in report["participants"]))
        self.assertIsNone(report["uplift_total_chf"])

    def test_year_without_readings_reports_no_data(self):
        report = self._report(year=2024)

        self.assertFalse(report["has_data"])
        self.assertEqual(report["totals"]["produced_kwh"], 0.0)
        self.assertIsNone(report["totals"]["self_consumption_rate"])
        self.assertEqual(report["participants"], [])
        self.assertEqual(len(report["months"]), 12)


class AnnualReportValidationTests(AnnualReportTestCase):
    def test_interval_change_at_midnight_preserves_both_days(self):
        MeterReading.objects.create(
            metering_point=self.consumption_mp, timestamp=datetime(2026, 6, 16, tzinfo=ZURICH),
            resolution=ReadingResolution.HOURLY, energy_kwh=2,
        )
        self.assertEqual(self._report()["totals"]["imported_kwh"], 8)

    def test_daily_readings_must_use_the_same_midnight(self):
        for meter, direction, hour in ((self.consumption_mp, "in", 0), (self.production_mp, "out", 2)):
            MeterReading.objects.create(
                metering_point=meter, timestamp=datetime(2026, 6, 16, hour, tzinfo=ZURICH),
                resolution=ReadingResolution.DAILY, direction=direction, energy_kwh=10,
            )
        report = self._get(self.owner, year=2026, zev_id=self.zev.pk)
        self.assertEqual(report.status_code, 422)
        self.assertEqual(report.data["params"], {"reason": "interval"})

    def test_mixed_intervals_block_current_and_comparison_years_and_statements(self):
        self.production_mp.readings.update(resolution=ReadingResolution.HOURLY)
        for year in (2026, 2027):
            report = self._get(self.owner, year=year, zev_id=self.zev.pk)
            self.assertEqual(report.status_code, 422)
            self.assertEqual(report.data["params"], {"reason": "interval"})
        statement = self.client.get("/api/v1/invoices/invoices/annual-statement/", {
            "year": 2026, "zev_id": self.zev.pk, "participant_id": self.consumer.pk,
        })
        self.assertEqual(statement.status_code, 422)
        self.assertEqual(statement.data["code"], "inconsistent_readings")
        with self.assertRaises(AnnualStatementRenderError):
            build_annual_statements_zip(self.zev, 2026)

    def test_negative_readings_are_rejected_even_when_timestamp_totals_are_positive(self):
        bad_mp = self._metering_point("CH-AR-BAD", MeteringPointType.CONSUMPTION, self.consumer)
        for year in (2025, 2026):
            for direction in (ReadingDirection.IN, ReadingDirection.OUT):
                with self.subTest(year=year, direction=direction):
                    ts = datetime(year, 6, 16, 12, 0, tzinfo=ZURICH)
                    self._reading(self.consumption_mp, ts, "2", direction)
                    self._reading(bad_mp, ts, "-1", direction)
                    with self.assertRaisesRegex(InvalidAllocationInputError, "non-negative"):
                        build_annual_report(self.zev, 2026)
                    bad_mp.readings.all().delete()

    def test_negative_readings_outside_the_zev_and_report_years_are_ignored(self):
        other_mp = MeteringPoint.objects.create(
            zev=self.other_zev, meter_id="CH-AR-OTHER", meter_type=MeteringPointType.CONSUMPTION,
        )
        for mp, ts in (
            (other_mp, datetime(2026, 6, 15, 12, 0, tzinfo=ZURICH)),
            (self.consumption_mp, datetime(2024, 12, 31, 23, 45, tzinfo=ZURICH)),
            (self.consumption_mp, datetime(2027, 1, 1, 0, 0, tzinfo=ZURICH)),
        ):
            self._reading(mp, ts, "-1", ReadingDirection.IN)

        report = build_annual_report(self.zev, 2026)
        self.assertEqual(report["totals"]["consumed_kwh"], 10.0)
        self.assertIsNone(report["previous_totals"])


class AnnualReportAccessTests(AnnualReportTestCase):
    def test_admin_can_read_any_zev(self):
        resp = self._get(self.admin, year=2026, zev_id=str(self.zev.pk))

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["has_data"])

    def test_viewer_can_only_read_the_granted_zev(self):
        viewer = make_user("ar_viewer")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)

        granted = self._get(viewer, year=2026, zev_id=str(self.zev.pk))
        self.assertEqual(granted.status_code, 200)
        self.assertEqual(granted.data["participants"], self._report()["participants"])
        self.assertEqual(self._get(viewer, year=2026, zev_id=str(self.other_zev.pk)).status_code, 403)

    def test_owner_cannot_read_another_owners_zev(self):
        resp = self._get(self.owner, year=2026, zev_id=str(self.other_zev.pk))

        self.assertEqual(resp.status_code, 403)

    def test_participant_is_forbidden(self):
        resp = self._get(self.puser, year=2026, zev_id=str(self.zev.pk))

        self.assertEqual(resp.status_code, 403)

    def test_anonymous_is_rejected(self):
        resp = self.client.get(ANNUAL_REPORT, {"year": 2026, "zev_id": str(self.zev.pk)})

        self.assertEqual(resp.status_code, 401)

    def test_zev_id_is_required(self):
        resp = self._get(self.owner, year=2026)

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "zev_id is required.")

    def test_year_is_required_and_bounded(self):
        missing = self._get(self.owner, zev_id=str(self.zev.pk))
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.data["error"], "year is required.")

        # The previous year is read too, so year 1 has nothing to compare with.
        first = self._get(self.owner, year=1, zev_id=str(self.zev.pk))
        self.assertEqual(first.status_code, 400)

    def test_unknown_or_malformed_zev_is_404(self):
        for zev_id in ("00000000-0000-0000-0000-000000000000", "not-a-uuid"):
            resp = self._get(self.admin, year=2026, zev_id=zev_id)
            self.assertEqual(resp.status_code, 404, zev_id)
