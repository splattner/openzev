"""Feed-in quantities and signed proceeds in the producer tax overview."""

from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest

from metering.models import MeterReading, ReadingDirection
from tariffs.models import EnergyType, FeedInRole
from testing import factories
from zev.models import MeteringPointType

from .engine import generate_invoice
from .financial_summary import generate_financial_summary_pdf
from .models import InvoiceItem, InvoiceStatus
from .pdf import _render_template


def _summary(participant):
    participant.zev.invoice_language = "en"
    with (
        patch("invoices.financial_summary._render_template", wraps=_render_template) as render,
        patch("invoices.financial_summary.render_pdf") as pdf,
    ):
        generate_financial_summary_pdf(participant.zev, participant, 2026)
    return render.call_args.args[1], pdf.call_args.args[0]


def _historical_invoice(participant, start, end, kwh, amount):
    # No approval timestamp or local direction on these older invoices.
    invoice = factories.InvoiceFactory(
        zev=participant.zev, participant=participant, period_start=start, period_end=end,
        status=InvoiceStatus.APPROVED, approved_at=None, total_feed_in_kwh=kwh,
    )
    factories.InvoiceItemFactory(
        invoice=invoice, item_type=InvoiceItem.ItemType.FEED_IN, description="Export",
        quantity_kwh=kwh, unit_price_chf=Decimal(amount) / kwh, total_chf=amount,
    )
    return invoice


@pytest.mark.parametrize("rate,base_chf,net_chf", [
    ("0.04000", "6.00", "6.40"),
    ("-0.04000", "-6.00", "-5.60"),
])
def test_direct_base_and_add_on_count_the_same_exports_once(participant, rate, base_chf, net_chf):
    zev = participant.zev
    base = factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=rate)
    hkn = factories.TariffFactory(
        zev=zev, name="HKN", energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON,
        valid_from=date(2026, 1, 15),
    )
    factories.TariffPeriodFactory(tariff=hkn, price_chf_per_kwh=Decimal("0.004"))
    production = factories.assignment_for(participant, meter_type=MeteringPointType.PRODUCTION)
    for day, kwh in [(5, 50), (20, 100)]:
        MeterReading.objects.create(
            metering_point=production.metering_point, timestamp=datetime(2026, 1, day, 12, tzinfo=timezone.utc),
            direction=ReadingDirection.OUT, energy_kwh=kwh,
        )
    invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
    invoice.status = InvoiceStatus.APPROVED
    invoice.save(update_fields=["status"])

    report, html = _summary(participant)

    totals = report["totals"]
    assert totals["feed_in_kwh"] == "150.00"
    assert totals["feed_in"] == totals["net_proceeds"] == net_chf
    assert f"{net_chf} CHF" in html
    assert html.count("Total net proceeds") == 2
    assert "At least one invoice" not in html
    january = report["monthly_rows"][0]
    assert january["feed_in"] == january["total"] == net_chf
    assert len(report["tariff_rows"]) == 2
    assert {
        row["description"]: (row["quantity_kwh"], row["unit_price"], row["total_chf"])
        for row in report["tariff_rows"]
    } == {
        base.name: ("150.00", rate, base_chf),
        hkn.name: ("100.00", "0.00400", "0.40"),
    }


def test_historical_export_charge_and_credit_net_across_periods(participant):
    # The newer quarter replaces this January invoice, including its export total.
    _historical_invoice(participant, date(2026, 1, 1), date(2026, 1, 31), kwh=50, amount=-2)
    _historical_invoice(participant, date(2026, 1, 1), date(2026, 3, 31), kwh=150, amount=6)
    april = _historical_invoice(participant, date(2026, 4, 1), date(2026, 4, 30), kwh=100, amount=-4)
    factories.InvoiceItemFactory(
        invoice=april, quantity_kwh=15, unit_price_chf=Decimal("-0.20"), total_chf=-3, is_local_sale=None,
    )

    report, _ = _summary(participant)

    totals = report["totals"]
    assert totals["feed_in_kwh"] == "250.00"
    assert totals["feed_in"] == "-2.00"
    assert totals["net_local"] == "3.00"
    assert totals["net_proceeds"] == "1.00"
    assert [(row["feed_in"], row["total"]) for row in report["monthly_rows"][:4]] == [
        ("-2.00", "-2.00"), ("-2.00", "-2.00"), ("-2.00", "-2.00"), ("4.00", "7.00"),
    ]
    export = next(row for row in report["tariff_rows"] if row["description"] == "Export")
    assert (export["quantity_kwh"], export["unit_price"], export["total_chf"]) == ("250.00", "-0.00800", "-2.00")


def test_zero_export_total_is_never_inferred_from_tariff_lines(participant):
    invoice = factories.InvoiceFactory(zev=participant.zev, participant=participant, status=InvoiceStatus.PAID)
    factories.InvoiceItemFactory(
        invoice=invoice, item_type=InvoiceItem.ItemType.FEED_IN, description="Export",
        quantity_kwh=100, unit_price_chf=Decimal("-0.04"), total_chf=-4,
    )

    report, html = _summary(participant)

    assert report["totals"]["feed_in_kwh"] == "0.00"
    assert report["totals"]["feed_in"] == "4.00"
    assert report["tariff_rows"][0]["quantity_kwh"] == "100.00"
    assert "At least one invoice records 0 kWh exported" in html


@pytest.mark.parametrize("sold,consumed,exported", [
    ("100.00", "0.00", "0.00"),
    ("0.00", "100.00", "0.00"),
    ("0.00", "0.00", "100.00"),
    ("50.00", "10.00", "0.0040"),
])
def test_energy_without_a_tariff_appears_in_the_summary_only(participant, sold, consumed, exported):
    factories.InvoiceFactory(
        zev=participant.zev, participant=participant, status=InvoiceStatus.APPROVED,
        total_local_sold_kwh=sold, total_local_kwh=consumed, total_feed_in_kwh=exported,
    )

    report, html = _summary(participant)

    totals = report["totals"]
    assert totals["local_sold_kwh"] == sold
    assert totals["local_consumed_kwh"] == consumed
    assert totals["feed_in_kwh"] == exported
    assert totals["net_proceeds"] == "0.00"
    for quantity in (sold, consumed, exported):
        assert f"{quantity} kWh" in html
    assert "No invoice data" not in html
    assert "Applied tariffs" not in html
    assert "Breakdown by month" not in html


def test_no_tariffs_and_no_recorded_energy_show_the_empty_state(participant):
    factories.InvoiceFactory(zev=participant.zev, participant=participant, status=InvoiceStatus.APPROVED)

    _, html = _summary(participant)

    assert "No invoice data for this year." in html
    assert "Total net proceeds" not in html


@pytest.mark.parametrize("kwh,rate,charge,average", [
    (10, "0.00460", "0.05", "-0.00500"),
    (5000, "0.00000", "0.01", "0.00000"),
    (0, "0.00000", "0.00", "0.00000"),
])
def test_effective_price_uses_billed_cents_and_avoids_negative_zero(participant, kwh, rate, charge, average):
    invoice = factories.InvoiceFactory(
        zev=participant.zev, participant=participant, status=InvoiceStatus.APPROVED,
        period_end=date(2026, 3, 31), total_feed_in_kwh=kwh,
    )
    factories.InvoiceItemFactory(
        invoice=invoice, item_type=InvoiceItem.ItemType.FEED_IN, quantity_kwh=kwh,
        unit_price_chf=rate, total_chf=charge,
    )

    report, html = _summary(participant)

    assert report["tariff_rows"][0]["unit_price"] == average
    assert "Avg. price/kWh" in html
    assert f">{average}</td>" in html
    assert ">-0.00</td>" not in html
    assert ">-0.00000</td>" not in html
