"""Check persisted invoices across assignment, tariff and VAT changes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal as D

import pytest
from django.db import connection, connections

from accounts.models import VatRate
from metering.models import MeterReading, ReadingDirection
from tariffs.models import BillingMode, EnergyType, TariffCategory
from testing import factories
from testing.helpers import clear_vat_rates
from zev.models import AllocationMode, InvoiceRounding, MeteringPointType, VatMode

from .engine import TariffResolver, generate_invoice, generate_invoices_for_zev
from .models import ChargeVatTreatment
from .test_charges import JAN, JAN_END, charge, registered_zev
from .test_percentage_bands_engine import _percentage_tariff


@pytest.fixture(params=[VatMode.REGISTERED, VatMode.INCLUSIVE])
def mixed_billing_case(request):
    vat_mode = request.param
    zev = factories.ZevFactory(
        start_date=JAN, vat_mode=vat_mode,
        vat_number="CHE-123.456.789" if vat_mode == VatMode.REGISTERED else "",
        invoice_rounding=InvoiceRounding.FIVE_RAPPEN, itemize_tariff_bands=True,
        invoice_language="de",
    )
    alice = factories.ParticipantFactory(zev=zev, valid_from=JAN, allocation_weight=D("1"))
    bob = factories.ParticipantFactory(zev=zev, valid_from=date(2026, 1, 16), allocation_weight=D("3"))
    meter = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.BIDIRECTIONAL)
    factories.MeteringPointAssignmentFactory(
        metering_point=meter, participant=alice, valid_from=JAN, valid_to=date(2026, 1, 10),
        allocation_mode=AllocationMode.PERSONAL,
    )
    factories.MeteringPointAssignmentFactory(
        metering_point=meter, participant=alice, valid_from=date(2026, 1, 15),
        allocation_mode=AllocationMode.COMMUNITY,
    )
    for day, hour, consumption, production in (
        (5, 8, "10", None),
        (7, 12, "8", "4"),
        (12, 12, "6", "1"),  # assignment gap
        (15, 12, "4", None),  # community, before Bob joins
        (20, 12, "12", None),
        (25, 20, "8", "12"),
        (27, 8, "4", None),
    ):
        for direction, kwh in ((ReadingDirection.IN, consumption), (ReadingDirection.OUT, production)):
            if kwh is not None:
                MeterReading.objects.create(
                    metering_point=meter, timestamp=datetime(2026, 1, day, hour, tzinfo=timezone.utc),
                    energy_kwh=D(kwh), direction=direction,
                )

    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.20")
    factories.flat_tariff(zev, energy_type=EnergyType.LOCAL, price="0.13")
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price="0.08")
    _percentage_tariff(zev, name="Grid levy", energy_type=EnergyType.GRID)
    factories.TariffFactory(
        zev=zev, name="Meter fee", category=TariffCategory.METERING,
        billing_mode=BillingMode.PER_METERING_POINT_MONTHLY_FEE, energy_type=None,
        fixed_price_chf=D("10.00"),
    )
    charge(zev, amount="4.00", vat_treatment=ChargeVatTreatment.PASS_THROUGH, participants=[alice])
    charge(zev, amount="6.00", day=date(2026, 1, 20), description="Repair")
    return zev, alice, bob


@pytest.mark.django_db
def test_persisted_mixed_meter_invoice(mixed_billing_case):
    zev, alice, bob = mixed_billing_case
    invoices, failures = generate_invoices_for_zev(zev, JAN, JAN_END)
    assert failures == []
    by_participant = {invoice.participant_id: invoice for invoice in invoices}
    for participant, grid, exported in ((alice, D("22"), D("1")), (bob, D("12"), D("3"))):
        invoice = by_participant[participant.pk]
        invoice.refresh_from_db()
        assert invoice.total_local_kwh == invoice.total_local_sold_kwh == D("6")
        assert invoice.total_grid_kwh == grid
        assert invoice.total_feed_in_kwh == exported
        assert invoice.local_sale_chf == D("0.78")
        assert invoice.local_sale_feed_in_chf == D("0.48")
        assert invoice.items.filter(description__startswith="Meter fee").count() == 1
        levies = invoice.items.filter(description__startswith="Grid levy")
        assert levies.count() == (4 if participant == alice else 2)

    alice_invoice = by_participant[alice.pk]
    high_levy = alice_invoice.items.get(description="Grid levy – HT (Hochtarif) (60% von CHF 0.2/kWh)")
    meter_fee = alice_invoice.items.get(description__startswith="Meter fee")
    postage = alice_invoice.items.get(description="Porto")
    assert high_levy.quantity_kwh == D("4")
    assert meter_fee.quantity_kwh == postage.quantity_kwh == D("1")
    assert postage.unit_price_chf == postage.total_chf == D("4.00")

    totals = [alice_invoice.total_chf, by_participant[bob.pk].total_chf]
    if zev.vat_mode == VatMode.REGISTERED:
        assert totals == [D("18.25"), D("15.50")]
        # 5 Rappen rounding would hide a centime error in the VAT base or VAT.
        assert [(invoice.vat_base_chf, invoice.vat_chf) for invoice in (alice_invoice, by_participant[bob.pk])] == [
            (D("13.90"), D("1.13")), (D("15.06"), D("1.22")),
        ]
        assert alice_invoice.pass_through_chf == D("4")
        assert (high_levy.unit_price_chf, high_levy.total_chf) == (D("0.12"), D("0.48"))
        assert (meter_fee.unit_price_chf, meter_fee.total_chf) == (D("2.50"), D("2.50"))
    else:
        assert totals == [D("17.95"), D("15.20")]
        assert alice_invoice.embedded_vat_chf == D("0.83")
        assert (high_levy.unit_price_chf, high_levy.total_chf) == (D("0.12972"), D("0.52"))
        assert (meter_fee.unit_price_chf, meter_fee.total_chf) == (D("2.70250"), D("2.70"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires a concurrent charge update")
def test_charge_vat_edit_during_reading_pricing_reaches_the_draft(monkeypatch):
    clear_vat_rates()
    VatRate.objects.create(valid_from=JAN, rate=D("0.081"))
    zev = registered_zev()
    participant = factories.ParticipantFactory(zev=zev, valid_from=JAN)
    postage = charge(zev, amount="100.00")
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.20")
    MeterReading.objects.create(
        metering_point=factories.assignment_for(participant).metering_point,
        timestamp=datetime(2026, 1, 5, 12, tzinfo=timezone.utc), energy_kwh=D("5"),
    )

    def edit_postage():
        try:
            postage.vat_treatment = ChargeVatTreatment.PASS_THROUGH
            postage.save(update_fields=["vat_treatment", "updated_at"])
        finally:
            connections.close_all()

    price_at = TariffResolver.price_at

    def price_during_edit(*args, **kwargs):
        # Commit on another connection before the reading stream finishes.
        pool.submit(edit_postage).result(timeout=10)
        return price_at(*args, **kwargs)

    with ThreadPoolExecutor(max_workers=1) as pool:
        monkeypatch.setattr(TariffResolver, "price_at", price_during_edit)
        invoice = generate_invoice(participant, JAN, JAN_END)

    invoice.refresh_from_db()
    assert invoice.pass_through_chf == D("100.00")
    assert invoice.vat_base_chf == D("1.00")
    assert invoice.vat_chf == D("0.08")
    assert invoice.total_chf == D("101.08")
