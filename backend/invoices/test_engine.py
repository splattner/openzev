from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase
from django.utils.timezone import localdate

from accounts.models import User, UserRole
from metering.models import MeterReading, ReadingDirection
from tariffs.models import BillingMode, EnergyType, PeriodType, Tariff, TariffCategory, TariffPeriod
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType, Participant
from .engine import generate_invoice
from testing.helpers import create_managed_zev


class InvoiceEngineTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner",
            password="secret",
            role=UserRole.USER,
        )
        self.zev = create_managed_zev(
            name="openZEV Demo",
            owner=self.owner,
            zev_type="vzev",
            invoice_prefix="INV",
        )
        self.participant = Participant.objects.create(
            zev=self.zev,
            first_name="Alice",
            last_name="Muster",
            email="alice@example.com",
            valid_from=date(2026, 1, 1),
        )
        self.consumption_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="MP-C-1",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        self.production_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="MP-P-1",
            meter_type=MeteringPointType.PRODUCTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=self.consumption_mp,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )
        MeteringPointAssignment.objects.create(
            metering_point=self.production_mp,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )

        for energy_type, price in [
            (EnergyType.LOCAL, Decimal("0.15")),
            (EnergyType.GRID, Decimal("0.25")),
            (EnergyType.FEED_IN, Decimal("0.08")),
        ]:
            tariff = Tariff.objects.create(
                zev=self.zev,
                name=f"{energy_type} tariff",
                category=TariffCategory.ENERGY,
                billing_mode=BillingMode.ENERGY,
                energy_type=energy_type,
                valid_from=date(2026, 1, 1),
            )
            TariffPeriod.objects.create(
                tariff=tariff,
                period_type=PeriodType.FLAT,
                price_chf_per_kwh=price,
            )

    def test_generate_invoice_prices_local_and_grid_energy(self):
        MeterReading.objects.create(
            metering_point=self.consumption_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("10.0"),
            direction=ReadingDirection.IN,
        )
        MeterReading.objects.create(
            metering_point=self.production_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("6.0"),
            direction=ReadingDirection.OUT,
        )

        invoice = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))

        self.assertEqual(invoice.total_local_kwh, Decimal("6.0000"))
        self.assertEqual(invoice.total_grid_kwh, Decimal("4.0000"))
        self.assertEqual(invoice.total_feed_in_kwh, Decimal("0.0000"))
        self.assertEqual(invoice.subtotal_chf, Decimal("1.00"))
        self.assertEqual(invoice.total_chf, Decimal("1.00"))
        self.assertEqual(invoice.items.count(), 3)

    def test_generate_invoice_rounds_feed_in_half_up(self):
        """``total_feed_in_kwh`` quantizes with ROUND_HALF_UP like its sibling
        totals: an exact .00005 tie must round up, not to even (banker's).

        Two producers of 0.0001 kWh each and 0.0001 kWh consumption give the
        participant an exported share of 0.0001 × 1/2 — a tie at the fifth
        decimal, which is only reachable through the producer-share split
        (readings themselves are 4-decimal)."""
        other_production_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="MP-P-2",
            meter_type=MeteringPointType.PRODUCTION,
        )
        MeterReading.objects.create(
            metering_point=self.production_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("0.0001"),
            direction=ReadingDirection.OUT,
        )
        MeterReading.objects.create(
            metering_point=other_production_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("0.0001"),
            direction=ReadingDirection.OUT,
        )
        MeterReading.objects.create(
            metering_point=self.consumption_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("0.0001"),
            direction=ReadingDirection.IN,
        )

        invoice = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))

        self.assertEqual(invoice.total_feed_in_kwh, Decimal("0.0001"))

    def test_generate_invoice_sets_provisional_dates_from_zev_payment_term(self):
        self.zev.payment_term_days = 14
        self.zev.save(update_fields=["payment_term_days"])

        invoice = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))

        self.assertEqual(invoice.invoice_date, localdate())
        self.assertEqual(invoice.due_date, localdate() + timedelta(days=14))

    def test_generate_invoice_separates_categories_and_fixed_fees(self):
        grid_tariff = Tariff.objects.create(
            zev=self.zev,
            name="Grid usage fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=grid_tariff,
            period_type=PeriodType.FLAT,
            price_chf_per_kwh=Decimal("0.05"),
        )
        levy_tariff = Tariff.objects.create(
            zev=self.zev,
            name="Federal levy",
            category=TariffCategory.LEVIES,
            billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=levy_tariff,
            period_type=PeriodType.FLAT,
            price_chf_per_kwh=Decimal("0.02"),
        )
        Tariff.objects.create(
            zev=self.zev,
            name="Metering basic fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.MONTHLY_FEE,
            fixed_price_chf=Decimal("12.00"),
            valid_from=date(2026, 1, 1),
        )
        Tariff.objects.create(
            zev=self.zev,
            name="Annual admin fee",
            category=TariffCategory.LEVIES,
            billing_mode=BillingMode.YEARLY_FEE,
            fixed_price_chf=Decimal("120.00"),
            valid_from=date(2026, 1, 1),
        )

        MeterReading.objects.create(
            metering_point=self.consumption_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("10.0"),
            direction=ReadingDirection.IN,
        )
        MeterReading.objects.create(
            metering_point=self.production_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("6.0"),
            direction=ReadingDirection.OUT,
        )

        invoice = generate_invoice(self.participant, date(2026, 1, 15), date(2026, 1, 31))

        self.assertEqual(invoice.subtotal_chf, Decimal("23.28"))
        categories = {item.description: item.tariff_category for item in invoice.items.all()}
        self.assertEqual(categories["Grid usage fee"], TariffCategory.GRID_FEES)
        self.assertEqual(categories["Federal levy"], TariffCategory.LEVIES)

        fixed_items = {item.description: item for item in invoice.items.filter(unit="month")}
        self.assertEqual(fixed_items["Metering basic fee (1 Monat)"].total_chf, Decimal("12.00"))
        self.assertEqual(fixed_items["Annual admin fee (1 monatliche Rate der Jahresgeb\u00fchr)"].total_chf, Decimal("10.00"))

    def test_fixed_fees_bill_each_touched_month_without_proration(self):
        Tariff.objects.create(
            zev=self.zev,
            name="Monthly service fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.MONTHLY_FEE,
            fixed_price_chf=Decimal("12.00"),
            valid_from=date(2026, 1, 1),
        )
        Tariff.objects.create(
            zev=self.zev,
            name="Annual platform fee",
            category=TariffCategory.LEVIES,
            billing_mode=BillingMode.YEARLY_FEE,
            fixed_price_chf=Decimal("120.00"),
            valid_from=date(2026, 1, 1),
        )

        invoice = generate_invoice(self.participant, date(2026, 1, 15), date(2026, 2, 14))

        fixed_items = {item.description: item for item in invoice.items.filter(unit="month")}
        self.assertEqual(fixed_items["Monthly service fee (2 Monate)"].total_chf, Decimal("24.00"))
        self.assertEqual(fixed_items["Annual platform fee (2 monatliche Raten der Jahresgeb\u00fchr)"].total_chf, Decimal("20.00"))

    def test_per_metering_point_fees_bill_per_metering_point_month(self):
        Tariff.objects.create(
            zev=self.zev,
            name="Metering operation fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.PER_METERING_POINT_MONTHLY_FEE,
            fixed_price_chf=Decimal("3.00"),
            valid_from=date(2026, 1, 1),
        )
        Tariff.objects.create(
            zev=self.zev,
            name="Metering annual levy",
            category=TariffCategory.LEVIES,
            billing_mode=BillingMode.PER_METERING_POINT_YEARLY_FEE,
            fixed_price_chf=Decimal("120.00"),
            valid_from=date(2026, 1, 1),
        )

        invoice = generate_invoice(self.participant, date(2026, 1, 15), date(2026, 2, 14))

        fixed_items = {item.description: item for item in invoice.items.filter(unit="month")}
        self.assertEqual(fixed_items["Metering operation fee (4 Messpunkt-Monate)"].total_chf, Decimal("12.00"))
        self.assertEqual(fixed_items["Metering annual levy (4 monatliche Raten pro Messpunkt)"].total_chf, Decimal("40.00"))

        # Two months across two meters, not four months for each meter.
        self.zev.invoice_language = "it"
        self.zev.save(update_fields=["invoice_language"])
        invoice = generate_invoice(self.participant, date(2026, 3, 1), date(2026, 4, 30))
        descriptions = set(invoice.items.filter(unit="month").values_list("description", flat=True))
        self.assertIn("Metering operation fee (4 mensilità complessive per i punti di misura)", descriptions)
        self.assertIn("Metering annual levy (4 rate mensili complessive per i punti di misura)", descriptions)

    def test_deactivating_a_meter_does_not_rewrite_a_past_periods_fee(self):
        """Regression for #408.

        ``MeteringPoint.is_active`` is a present-state boolean; consulting it
        while pricing a past period let an operator action taken today change
        what that period cost. Generate, deactivate, regenerate — the amount
        must not move.
        """
        Tariff.objects.create(
            zev=self.zev,
            name="Metering operation fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.PER_METERING_POINT_MONTHLY_FEE,
            fixed_price_chf=Decimal("5.00"),
            valid_from=date(2026, 1, 1),
        )

        before = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))
        before_total = before.items.get(unit="month").total_chf

        MeteringPoint.objects.filter(zev=self.zev).update(is_active=False)

        after = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))
        after_total = after.items.get(unit="month").total_chf

        self.assertEqual(after_total, before_total)

    def test_ending_the_assignment_stops_the_per_metering_point_fee(self):
        """The temporal lever that *does* stop the fee, and only from the month
        after the assignment ends — which is the behaviour ``is_active`` was
        being misused for."""
        Tariff.objects.create(
            zev=self.zev,
            name="Metering operation fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.PER_METERING_POINT_MONTHLY_FEE,
            fixed_price_chf=Decimal("5.00"),
            valid_from=date(2026, 1, 1),
        )
        MeteringPointAssignment.objects.filter(participant=self.participant).update(
            valid_to=date(2026, 1, 31)
        )

        january = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))
        february = generate_invoice(self.participant, date(2026, 2, 1), date(2026, 2, 28))

        self.assertTrue(january.items.filter(unit="month").exists())
        self.assertFalse(february.items.filter(unit="month").exists())

    def test_percentage_of_energy_billing_mode(self):
        """
        Percentage-of-energy tariff: effective price per kWh = sum of all GRID
        ENERGY-mode tariffs × (percentage / 100), applied to the tariff's own
        energy_type (here: LOCAL — the primary use-case).

        Setup:
          GRID energy tariffs (3 categories, all BillingMode.ENERGY):
            energy category:   0.25 CHF/kWh  (from setUp)
            grid_fees:          0.05 CHF/kWh
            levies:             0.02 CHF/kWh
          → grid base sum = 0.32 CHF/kWh

          Percentage tariff: 50% of GRID base → effective = 0.16 CHF/kWh
          Applied to: LOCAL energy (energy_type=LOCAL)

          Readings: 10 kWh consumed, 6 kWh produced (same timestamp, sole participant)
            → local = 6 kWh, grid = 4 kWh
          → Percentage item total = 6 × 0.16 = 0.96 CHF
        """
        grid_fee = Tariff.objects.create(
            zev=self.zev,
            name="Grid fee",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(tariff=grid_fee, period_type=PeriodType.FLAT, price_chf_per_kwh=Decimal("0.05"))

        levy = Tariff.objects.create(
            zev=self.zev,
            name="Federal levy",
            category=TariffCategory.LEVIES,
            billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(tariff=levy, period_type=PeriodType.FLAT, price_chf_per_kwh=Decimal("0.02"))

        surcharge = Tariff.objects.create(
            zev=self.zev,
            name="Surcharge 50%",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY,
            energy_type=EnergyType.LOCAL,  # applies to local kWh, priced as % of GRID base
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=surcharge, period_type=PeriodType.FLAT, percentage=Decimal("50.00"),
        )

        MeterReading.objects.create(
            metering_point=self.consumption_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("10.0"),
            direction=ReadingDirection.IN,
        )
        MeterReading.objects.create(
            metering_point=self.production_mp,
            timestamp=datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("6.0"),
            direction=ReadingDirection.OUT,
        )

        invoice = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))

        pct_items = invoice.items.filter(description__startswith="Surcharge 50%").order_by("total_chf")
        self.assertEqual(pct_items.count(), 2)
        self.assertEqual(pct_items.first().description, "Surcharge 50% (50% von CHF 0.32/kWh)")
        self.assertEqual(sum((item.total_chf for item in pct_items), Decimal("0")), Decimal("0.00"))
        self.assertEqual(sorted(item.total_chf for item in pct_items), [Decimal("-0.96"), Decimal("0.96")])
        self.assertTrue(all(item.unit == "kWh" for item in pct_items))

    def test_producer_gets_local_revenue_and_feed_in_only_for_export_share(self):
        consumer = Participant.objects.create(
            zev=self.zev,
            first_name="Bob",
            last_name="Consumer",
            email="bob@example.com",
            valid_from=date(2026, 1, 1),
        )
        consumer_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="MP-C-2",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=consumer_mp,
            participant=consumer,
            valid_from=date(2026, 1, 1),
        )

        producer_2 = Participant.objects.create(
            zev=self.zev,
            first_name="Charlie",
            last_name="Producer",
            email="charlie@example.com",
            valid_from=date(2026, 1, 1),
        )
        producer_2_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="MP-P-2",
            meter_type=MeteringPointType.PRODUCTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=producer_2_mp,
            participant=producer_2,
            valid_from=date(2026, 1, 1),
        )

        ts = datetime(2026, 1, 15, 0, 0, tzinfo=timezone.utc)
        MeterReading.objects.create(
            metering_point=self.production_mp,
            timestamp=ts,
            energy_kwh=Decimal("6.0"),
            direction=ReadingDirection.OUT,
        )
        MeterReading.objects.create(
            metering_point=producer_2_mp,
            timestamp=ts,
            energy_kwh=Decimal("4.0"),
            direction=ReadingDirection.OUT,
        )
        MeterReading.objects.create(
            metering_point=consumer_mp,
            timestamp=ts,
            energy_kwh=Decimal("5.0"),
            direction=ReadingDirection.IN,
        )

        alice_invoice = generate_invoice(self.participant, date(2026, 1, 1), date(2026, 1, 31))
        charlie_invoice = generate_invoice(producer_2, date(2026, 1, 1), date(2026, 1, 31))
        bob_invoice = generate_invoice(consumer, date(2026, 1, 1), date(2026, 1, 31))

        self.assertEqual(alice_invoice.total_feed_in_kwh, Decimal("3.0000"))
        self.assertEqual(charlie_invoice.total_feed_in_kwh, Decimal("2.0000"))

        alice_local_total = sum(
            (item.total_chf for item in alice_invoice.items.filter(item_type="local_energy")), Decimal("0")
        )
        charlie_local_total = sum(
            (item.total_chf for item in charlie_invoice.items.filter(item_type="local_energy")), Decimal("0")
        )
        bob_local_total = sum(
            (item.total_chf for item in bob_invoice.items.filter(item_type="local_energy")), Decimal("0")
        )
        self.assertEqual(alice_local_total, Decimal("-0.45"))
        self.assertEqual(charlie_local_total, Decimal("-0.30"))
        self.assertEqual(bob_local_total, Decimal("0.75"))

        alice_feed_in_total = sum(
            (item.total_chf for item in alice_invoice.items.filter(item_type="feed_in")), Decimal("0")
        )
        charlie_feed_in_total = sum(
            (item.total_chf for item in charlie_invoice.items.filter(item_type="feed_in")), Decimal("0")
        )
        self.assertEqual(alice_feed_in_total, Decimal("-0.24"))
        self.assertEqual(charlie_feed_in_total, Decimal("-0.16"))
