from datetime import date
from decimal import Decimal

import pytest

from tariffs.models import BillingMode, TariffCategory
from testing import factories

from .engine import generate_invoice, generate_invoices_for_zev

pytestmark = pytest.mark.django_db

JAN = date(2026, 1, 1)
MAR_END = date(2026, 3, 31)


def make_fee(zev, name, mode, price, *, valid_from=JAN, valid_to=None):
    return factories.TariffFactory(
        zev=zev, name=name, category=TariffCategory.METERING, billing_mode=mode, energy_type=None,
        fixed_price_chf=Decimal(price), valid_from=valid_from, valid_to=valid_to,
    )


def assert_fee_lines(invoice, expected, *, total):
    lines = invoice.items.values_list("description", "unit", "quantity_kwh", "total_chf")
    assert sorted(lines) == sorted(expected)
    assert invoice.total_chf == Decimal(total)


@pytest.mark.parametrize("mode, price, description", [
    (BillingMode.MONTHLY_FEE, "12.00", "Admin (1 month)"),
    (BillingMode.YEARLY_FEE, "144.00", "Admin (1 monthly installment of annual fee)"),
])
def test_plain_fee_matches_membership_in_preview_single_and_batch(mode, price, description):
    zev = factories.ZevFactory(invoice_language="en")
    leaver = factories.ParticipantFactory(zev=zev, valid_from=JAN, valid_to=date(2026, 1, 31))
    joiner = factories.ParticipantFactory(zev=zev, valid_from=date(2026, 3, 1))
    meter = factories.MeteringPointFactory(zev=zev)
    make_fee(zev, "Admin", mode, price)
    make_fee(zev, "Caretaker", BillingMode.SHARED_MONTHLY_FEE, "7.00")
    make_fee(zev, "Meter", BillingMode.PER_METERING_POINT_MONTHLY_FEE, "3.00")
    for member in (leaver, joiner):
        factories.MeteringPointAssignmentFactory(
            metering_point=meter, participant=member, valid_from=member.valid_from, valid_to=member.valid_to,
        )

    expected = [
        (description, "month", 1, Decimal("12.00")),
        ("Caretaker (1 month, share of community costs)", "month", 1, Decimal("7.00")),
        ("Meter (1 metering-point month)", "month", 1, Decimal("3.00")),
    ]
    for member in (leaver, joiner):
        preview = generate_invoice(member, JAN, MAR_END, preview=True)
        assert preview.total_chf == Decimal("22.00")
        assert_fee_lines(generate_invoice(member, JAN, MAR_END), expected, total="22.00")

    result = generate_invoices_for_zev(zev, JAN, MAR_END)
    assert result.failures == []
    assert {invoice.participant_id for invoice in result.invoices} == {leaver.pk, joiner.pk}
    for invoice in result.invoices:
        assert_fee_lines(invoice, expected, total="22.00")


def test_mid_month_membership_counts_whole_months_even_for_a_zero_fee():
    zev = factories.ZevFactory(invoice_language="en")
    member = factories.ParticipantFactory(zev=zev, valid_from=date(2026, 2, 17), valid_to=date(2026, 3, 10))
    make_fee(zev, "Admin", BillingMode.YEARLY_FEE, "96.00", valid_to=date(2026, 2, 16))
    make_fee(zev, "Admin", BillingMode.YEARLY_FEE, "120.00", valid_from=member.valid_from)
    make_fee(zev, "Support", BillingMode.MONTHLY_FEE, "0.00", valid_from=member.valid_to)

    invoice = generate_invoice(member, JAN, MAR_END)

    assert_fee_lines(invoice, [
        ("Admin (2 monthly installments of annual fee)", "month", 2, Decimal("20.00")),
        ("Support (1 month)", "month", 1, Decimal("0.00")),
    ], total="20.00")


def test_mid_month_price_change_charges_each_version_for_a_full_month():
    zev = factories.ZevFactory(invoice_language="en")
    member = factories.ParticipantFactory(zev=zev, valid_from=JAN)
    make_fee(zev, "Admin", BillingMode.MONTHLY_FEE, "12.00", valid_to=date(2026, 2, 14))
    make_fee(zev, "Admin", BillingMode.MONTHLY_FEE, "15.00", valid_from=date(2026, 2, 15))

    invoice = generate_invoice(member, date(2026, 2, 1), date(2026, 2, 28))

    assert_fee_lines(invoice, [
        ("Admin (1 month)", "month", 1, Decimal("12.00")),
        ("Admin (1 month)", "month", 1, Decimal("15.00")),
    ], total="27.00")


@pytest.mark.parametrize("period_start, tariff_start", [
    (date(2026, 1, 15), JAN),
    (JAN, date(2026, 1, 15)),
])
def test_no_plain_fee_if_membership_ended_before_the_billed_days(period_start, tariff_start):
    zev = factories.ZevFactory()
    member = factories.ParticipantFactory(zev=zev, valid_from=JAN, valid_to=date(2026, 1, 14))
    make_fee(zev, "Support", BillingMode.MONTHLY_FEE, "12.00", valid_from=tariff_start)
    make_fee(zev, "Admin", BillingMode.YEARLY_FEE, "120.00", valid_from=tariff_start)

    invoice = generate_invoice(member, period_start, MAR_END)

    assert not invoice.items.exists()
