"""VAT on invoices that carry local and feed-in credits (#957, #969).

See tariffs spec §4.8. At CHF 0.20/kWh a producer's 200 kWh sold locally earn
CHF 40.00; the ZEV charges a monthly fee of CHF 100.00. VAT is 8.1 %.
"""

from datetime import date, datetime, time, timezone as dt_timezone
from decimal import Decimal
from io import BytesIO

import pytest
from django.test import TestCase
from pypdf import PdfReader

from accounts.models import UserRole, VatRate
from invoices.annual_report import compute_producer_uplift
from invoices.engine import generate_invoice
from invoices.models import Charge, ChargeVatTreatment, CreditKind, InvoiceItem
from invoices.pdf import _build_template_context, generate_pdf
from invoices.test_helpers import make_user
from invoices.workflow import approve_invoice, correct_invoice, mark_invoice_paid, mark_invoice_sent
from metering.models import MeterReading, ReadingDirection
from tariffs.models import BillingMode, EnergyType, FeedInRole, PeriodType, Tariff, TariffCategory
from testing import factories
from testing.helpers import clear_vat_rates, create_managed_zev
from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType, VatMode

JAN = date(2026, 1, 1)
JAN_END = date(2026, 1, 31)


class _ProducerCreditVatBase:
    vat_mode = VatMode.REGISTERED

    def setUp(self):
        clear_vat_rates()
        VatRate.objects.create(rate=Decimal("0.0810"), valid_from=JAN)
        self.owner = make_user(f"pcv_owner_{id(self)}", UserRole.USER)
        self.zev = create_managed_zev(
            name="Producer Credit VAT ZEV", owner=self.owner, zev_type="vzev",
            start_date=JAN, billing_interval="monthly", invoice_prefix=f"PV{id(self) % 10000}",
        )
        self.zev.vat_mode = self.vat_mode
        self.zev.vat_number = "CHE-123.456.789" if self.vat_mode == VatMode.REGISTERED else ""
        self.zev.save(update_fields=["vat_mode", "vat_number"])
        factories.flat_tariff(self.zev, energy_type=EnergyType.LOCAL, price="0.20000")
        self.fee = Tariff.objects.create(
            zev=self.zev, name="Basic fee", category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.MONTHLY_FEE, fixed_price_chf=Decimal("100.00"),
            valid_from=JAN,
        )

    def _participant(self, first, last):
        return factories.ParticipantFactory(
            zev=self.zev, first_name=first, last_name=last,
            email=f"{first}.{last}@example.com".lower(), valid_from=JAN,
        )

    def _meter(self, participant, meter_type, meter_id, kwh, direction, mode=AllocationMode.PERSONAL):
        mp = MeteringPoint.objects.create(zev=self.zev, meter_type=meter_type, meter_id=meter_id)
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=participant, valid_from=JAN, allocation_mode=mode,
        )
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 5, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal(kwh), direction=direction,
        )
        return mp

    def _producer_and_consumer(self, consumption="200"):
        producer = self._participant("Paula", "Producer")
        consumer = self._participant("Carl", "Consumer")
        self._meter(producer, MeteringPointType.PRODUCTION, "CH-PCV-P", "200", ReadingDirection.OUT)
        self._meter(consumer, MeteringPointType.CONSUMPTION, "CH-PCV-C", consumption, ReadingDirection.IN)
        return producer, consumer

    def _exporting_producer(self):
        producer, _ = self._producer_and_consumer(consumption="100")
        factories.flat_tariff(self.zev, energy_type=EnergyType.FEED_IN, price="0.10000")
        return producer

    def _generate(self, participant):
        return generate_invoice(participant, JAN, JAN_END)


class ProducerCreditVatRegisteredTests(_ProducerCreditVatBase, TestCase):
    def test_vat_is_charged_on_the_zevs_supplies_not_on_the_net_of_the_credit(self):
        producer, _ = self._producer_and_consumer()

        invoice = self._generate(producer)

        self.assertEqual(invoice.subtotal_chf, Decimal("60.00"))  # 100.00 fee - 40.00 credit
        self.assertEqual(invoice.vat_base_chf, Decimal("100.00"))
        self.assertEqual(invoice.vat_chf, Decimal("8.10"))
        self.assertEqual(invoice.total_chf, Decimal("68.10"))

    def test_a_consumer_without_a_credit_is_unchanged(self):
        _, consumer = self._producer_and_consumer()

        invoice = self._generate(consumer)

        # fee 100.00 + 200 kWh local energy 40.00
        self.assertEqual(invoice.subtotal_chf, Decimal("140.00"))
        self.assertEqual(invoice.vat_base_chf, Decimal("140.00"))
        self.assertEqual(invoice.vat_chf, Decimal("11.34"))
        self.assertEqual(invoice.total_chf, Decimal("151.34"))

    def test_participant_with_only_local_producer_credits_owes_no_vat(self):
        producer, _ = self._producer_and_consumer()
        self.fee.delete()

        invoice = self._generate(producer)

        self.assertEqual(invoice.subtotal_chf, Decimal("-40.00"))
        self.assertEqual(invoice.vat_base_chf, Decimal("0.00"))
        self.assertEqual(invoice.vat_chf, Decimal("0.00"))
        self.assertEqual(invoice.total_chf, Decimal("-40.00"))

    def test_local_and_feed_in_credits_alone_owe_no_vat(self):
        producer = self._exporting_producer()
        self.fee.delete()

        invoice = self._generate(producer)

        self.assertEqual(invoice.items.get(item_type=InvoiceItem.ItemType.FEED_IN).total_chf, Decimal("-10.00"))
        self.assertEqual(invoice.subtotal_chf, Decimal("-30.00"))
        self.assertEqual(invoice.vat_base_chf, Decimal("0.00"))
        self.assertEqual(invoice.vat_chf, Decimal("0.00"))
        self.assertEqual(invoice.total_chf, Decimal("-30.00"))
        self.assertEqual(_build_template_context(invoice)["producer_credit_chf"], Decimal("-30.00"))
        # The annual report compares only the locally sold kWh with their export value.
        self.assertEqual(invoice.local_sale_chf, Decimal("20.00"))
        self.assertEqual(invoice.local_sale_feed_in_chf, Decimal("10.00"))
        self.assertEqual(compute_producer_uplift([invoice])["uplift_chf"], "10.00")

    def test_export_with_taxable_and_pass_through_charges(self):
        producer = self._exporting_producer()
        # Two equal shares. The CHF 30 expense share offsets both credits exactly.
        Charge.objects.create(
            zev=self.zev, description="Postage", amount_chf=Decimal("60.00"), charge_date=JAN,
            vat_treatment=ChargeVatTreatment.PASS_THROUGH,
        )
        Charge.objects.create(
            zev=self.zev, description="Repair", amount_chf=Decimal("20.00"), charge_date=JAN,
            vat_treatment=ChargeVatTreatment.TAXABLE,
        )

        invoice = self._generate(producer)

        self.assertEqual(invoice.subtotal_chf, Decimal("110.00"))
        self.assertEqual(invoice.vat_base_chf, Decimal("110.00"))  # fee and repair
        self.assertEqual(invoice.vat_chf, Decimal("8.91"))
        self.assertEqual(invoice.total_chf, Decimal("118.91"))
        context = _build_template_context(invoice)
        self.assertEqual(context["pass_through_chf"], Decimal("30.00"))
        self.assertEqual(context["producer_credit_chf"], Decimal("-30.00"))

    def _producer_with_export_charge(self):
        producer = self._participant("Paula", "Producer")
        self._meter(producer, MeteringPointType.PRODUCTION, "CH-PCV-FP", "100", ReadingDirection.OUT)
        # CHF 10.005 rounds to 10.01. Exclude exactly what the line settles.
        factories.flat_tariff(self.zev, energy_type=EnergyType.FEED_IN, price="-0.10005")
        return producer

    def test_negative_feed_in_price_keeps_the_positive_line_out_of_vat(self):
        invoice = self._generate(self._producer_with_export_charge())

        self.assertEqual(invoice.items.get(item_type=InvoiceItem.ItemType.FEED_IN).total_chf, Decimal("10.01"))
        self.assertEqual(invoice.subtotal_chf, Decimal("110.01"))
        self.assertEqual(invoice.vat_base_chf, Decimal("100.00"))
        self.assertEqual(invoice.vat_chf, Decimal("8.10"))
        self.assertEqual(invoice.total_chf, Decimal("118.11"))
        self.assertEqual(invoice.local_sale_chf, Decimal("0.00"))
        self.assertEqual(_build_template_context(invoice)["producer_credit_chf"], Decimal("10.01"))

    @pytest.mark.slow
    def test_default_pdf_reconciles_export_charge_and_pass_through(self):
        self.zev.invoice_language = "en"
        self.zev.save(update_fields=["invoice_language"])
        producer = self._producer_with_export_charge()
        Charge.objects.create(
            zev=self.zev, description="Postage", amount_chf=Decimal("30.00"), charge_date=JAN,
            vat_treatment=ChargeVatTreatment.PASS_THROUGH,
        )

        invoice = self._generate(producer)
        reader = PdfReader(BytesIO(generate_pdf(invoice)))
        text = "".join(page.extract_text() for page in reader.pages)
        totals = (
            "Supplies subtotal CHF 100.00 VAT (8.1%) CHF 8.10 Expenses passed on (no VAT) CHF 30.00 "
            "Producer settlement CHF 10.01 Total CHF 148.11"
        )
        self.assertIn(totals.replace(" ", ""), "".join(text.split()))

    def test_itemised_feed_in_bands_and_add_on_are_all_excluded(self):
        self.zev.itemize_tariff_bands = True
        self.zev.save(update_fields=["itemize_tariff_bands"])
        producer = self._participant("Paula", "Producer")
        meter = self._meter(producer, MeteringPointType.PRODUCTION, "CH-PCV-P", "100", ReadingDirection.OUT)
        MeterReading.objects.create(
            metering_point=meter, timestamp=datetime(2026, 1, 5, 22, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("100"), direction=ReadingDirection.OUT,
        )
        tariff = factories.TariffFactory(zev=self.zev, energy_type=EnergyType.FEED_IN, valid_from=JAN)
        factories.TariffPeriodFactory(
            tariff=tariff, period_type=PeriodType.HIGH, price_chf_per_kwh=Decimal("0.10000"),
            time_from=time(6), time_to=time(22),
        )
        factories.TariffPeriodFactory(
            tariff=tariff, period_type=PeriodType.LOW, price_chf_per_kwh=Decimal("-0.05000"),
            time_from=time(22), time_to=time(23, 59, 59),
        )
        hkn = factories.TariffFactory(
            zev=self.zev, name="HKN", energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON, valid_from=JAN,
        )
        factories.TariffPeriodFactory(tariff=hkn, price_chf_per_kwh=Decimal("0.01003"))

        invoice = self._generate(producer)

        exports = invoice.items.filter(item_type=InvoiceItem.ItemType.FEED_IN)
        self.assertCountEqual(
            exports.values_list("total_chf", flat=True), [Decimal("-10"), Decimal("5"), Decimal("-2.01")],
        )
        self.assertEqual(invoice.subtotal_chf, Decimal("92.99"))
        self.assertEqual(invoice.vat_base_chf, Decimal("100.00"))
        self.assertEqual(invoice.vat_chf, Decimal("8.10"))
        self.assertEqual(invoice.total_chf, Decimal("101.09"))

    def test_shared_feed_in_is_excluded_but_shared_consumption_is_taxed(self):
        alice = self._participant("Alice", "Member")
        bob = self._participant("Bob", "Member")
        self._meter(
            alice, MeteringPointType.PRODUCTION, "CH-PCV-SP", "200", ReadingDirection.OUT,
            mode=AllocationMode.COMMUNITY,
        )
        self._meter(
            bob, MeteringPointType.CONSUMPTION, "CH-PCV-SC", "100", ReadingDirection.IN,
            mode=AllocationMode.COMMUNITY,
        )
        factories.flat_tariff(self.zev, energy_type=EnergyType.FEED_IN, price="0.10000")

        for member in (alice, bob):
            invoice = self._generate(member)
            # Half of each flow: CHF 10 consumption, -10 local sale, -5 export.
            self.assertEqual(invoice.items.get(item_type=InvoiceItem.ItemType.FEED_IN).total_chf, Decimal("-5.00"))
            self.assertEqual(invoice.local_sale_chf, Decimal("10.00"))
            self.assertEqual(invoice.subtotal_chf, Decimal("95.00"))
            self.assertEqual(invoice.vat_base_chf, Decimal("110.00"))
            self.assertEqual(invoice.vat_chf, Decimal("8.91"))
            self.assertEqual(invoice.total_chf, Decimal("103.91"))

    def test_issued_feed_in_vat_is_preserved_in_pdf_context_and_reversal(self):
        producer = self._exporting_producer()
        invoice = self._generate(producer)
        # Reproduce a pre-#969 invoice: the export reduced its CHF 100 fee base.
        invoice.vat_base_chf = Decimal("90.00")
        invoice.vat_chf = Decimal("7.29")
        invoice.total_chf = Decimal("77.29")
        invoice.save(update_fields=["vat_base_chf", "vat_chf", "total_chf"])
        approve_invoice(invoice)
        mark_invoice_sent(invoice)
        mark_invoice_paid(invoice)

        preview = generate_invoice(producer, JAN, JAN_END, preview=True)
        self.assertEqual(preview.vat_base_chf, Decimal("100.00"))
        self.assertEqual(preview.vat_chf, Decimal("8.10"))
        self.assertEqual(preview.total_chf, Decimal("78.10"))
        invoice.refresh_from_db()
        self.assertEqual(invoice.vat_base_chf, Decimal("90.00"))
        self.assertEqual(_build_template_context(invoice)["producer_credit_chf"], Decimal("-20.00"))
        credit = correct_invoice(invoice, kind=CreditKind.REVERSAL, reason="Wrong readings")["credit"]
        self.assertEqual(credit.amount_chf, Decimal("77.29"))
        self.assertEqual(credit.vat_chf, Decimal("7.29"))

    def test_shared_producer_credit_does_not_reduce_vat_either(self):
        alice = self._participant("Alice", "Member")
        bob = self._participant("Bob", "Member")
        carol = self._participant("Carol", "Consumer")
        # A community-owned plant, shared by weight between all three members.
        self._meter(
            alice, MeteringPointType.PRODUCTION, "CH-PCV-SP", "200", ReadingDirection.OUT,
            mode=AllocationMode.COMMUNITY,
        )
        self._meter(carol, MeteringPointType.CONSUMPTION, "CH-PCV-SC", "200", ReadingDirection.IN)

        invoice = self._generate(alice)

        # 200 kWh sold locally, a third to each member: credit 13.33 against the fee.
        self.assertEqual(invoice.subtotal_chf, Decimal("86.67"))
        self.assertEqual(invoice.vat_base_chf, Decimal("100.00"))
        self.assertEqual(invoice.vat_chf, Decimal("8.10"))
        self.assertEqual(invoice.total_chf, Decimal("94.77"))
        self.assertEqual(self._generate(bob).total_chf, Decimal("94.77"))

    def test_a_genuine_credit_line_still_reduces_the_vat_base(self):
        producer, _ = self._producer_and_consumer()
        Tariff.objects.create(
            zev=self.zev, name="Goodwill", category=TariffCategory.LEVIES,
            billing_mode=BillingMode.YEARLY_FEE, fixed_price_chf=Decimal("-120.00"),
            valid_from=JAN,
        )

        invoice = self._generate(producer)

        # The goodwill line is a price reduction on the ZEV's own supply: -10.00 for the month.
        self.assertEqual(invoice.subtotal_chf, Decimal("50.00"))
        self.assertEqual(invoice.vat_base_chf, Decimal("90.00"))
        self.assertEqual(invoice.vat_chf, Decimal("7.29"))
        self.assertEqual(invoice.total_chf, Decimal("57.29"))


class _NoVatModeChecks:
    """``not_registered`` and ``inclusive`` charge no VAT and record no base."""

    subtotal = Decimal("60.00")
    export_subtotal = Decimal("70.00")
    embedded_vat = None

    def test_export_and_local_credits_settle_at_the_entered_prices(self):
        invoice = self._generate(self._exporting_producer())

        self.assertIsNone(invoice.vat_base_chf)
        self.assertEqual(invoice.vat_chf, Decimal("0.00"))
        self.assertEqual(invoice.embedded_vat_chf, self.embedded_vat)
        self.assertEqual(invoice.subtotal_chf, self.export_subtotal)
        self.assertEqual(invoice.total_chf, invoice.subtotal_chf)

    def test_no_vat_base_is_recorded_and_the_credit_nets_off_verbatim(self):
        producer, _ = self._producer_and_consumer()

        invoice = self._generate(producer)

        self.assertIsNone(invoice.vat_base_chf)
        self.assertEqual(invoice.vat_chf, Decimal("0.00"))
        self.assertEqual(invoice.subtotal_chf, self.subtotal)
        self.assertEqual(invoice.total_chf, self.subtotal)


class ProducerCreditVatNotRegisteredTests(_NoVatModeChecks, _ProducerCreditVatBase, TestCase):
    vat_mode = VatMode.NOT_REGISTERED


class ProducerCreditVatInclusiveTests(_NoVatModeChecks, _ProducerCreditVatBase, TestCase):
    vat_mode = VatMode.INCLUSIVE
    # The fee bears input VAT and is grossed (100.00 × 1.081); the credit is not.
    subtotal = Decimal("68.10")
    export_subtotal = Decimal("78.10")
    embedded_vat = Decimal("8.10")
