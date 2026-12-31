"""Annual documents disclose omitted periods without allocating cross-year revenue."""
import io
from datetime import date
from decimal import Decimal

import pytest
from pypdf import PdfReader

from accounts.models import AppSettings
from inbox.issuing import statement_participant_ids, summary_participant_ids
from testing import factories

from .annual_invoices import annual_invoices
from .annual_statement import generate_annual_statement_pdf
from .financial_summary import generate_financial_summary_pdf
from .models import Credit, CreditKind, InvoiceStatus, billed_invoices

pytestmark = pytest.mark.django_db


def bill(member, start, end, status=InvoiceStatus.SENT):
    invoice = factories.InvoiceFactory(
        zev=member.zev, participant=member, period_start=start, period_end=end,
        status=status, subtotal_chf=Decimal("42"), total_chf=Decimal("42"), total_feed_in_kwh=Decimal("100"),
    )
    factories.InvoiceItemFactory(
        invoice=invoice, item_type="feed_in", description="Export",
        quantity_kwh=Decimal("100"), unit_price_chf=Decimal("0.1125"), total_chf=Decimal("-11.25"),
    )
    return invoice


@pytest.fixture
def render_html(monkeypatch):
    monkeypatch.setattr("invoices.annual_statement.render_pdf", lambda html: html)
    monkeypatch.setattr("invoices.financial_summary.render_pdf", lambda html: html)


@pytest.mark.parametrize(("lang", "phrase", "credits"), [
    ("de", "jahresübergreifende Rechnungen", "zugehörige Gutschriften"),
    ("en", "bills spanning calendar years", "linked credits"),
    ("fr", "factures à cheval sur plusieurs années", "avoirs associés"),
    ("it", "fatture a cavallo di più anni", "note di credito"),
])
def test_both_pdfs_identify_excluded_periods_when_nothing_else_is_billed(render_html, lang, phrase, credits):
    settings = AppSettings.load()
    settings.date_format_short = AppSettings.SHORT_DATE_YYYY_MM_DD
    settings.save()
    zev = factories.ZevFactory(invoice_language=lang)
    member = factories.ParticipantFactory(zev=zev, valid_from=date(2025, 1, 1))
    invoice = bill(member, date(2025, 12, 15), date(2026, 1, 14))
    bill(member, invoice.period_start, invoice.period_end)  # Duplicate period in historical data.
    Credit.objects.create(
        zev=zev, participant=member, source_invoice=invoice, kind=CreditKind.ADJUSTMENT,
        credit_number="ADJUST-1", amount_chf=Decimal("2"), vat_mode=zev.vat_mode, reason="Adjustment",
    )
    for year in (2025, 2026):
        assert statement_participant_ids(zev, year) == summary_participant_ids(zev, year) == set()
        statement = generate_annual_statement_pdf(member, zev, year)
        summary = generate_financial_summary_pdf(zev, member, year)
        assert credits in statement
        for html in (statement, summary):
            assert phrase in html
            assert html.count("2025-12-15 – 2026-01-14") == 1
            assert invoice.invoice_number not in html and "ADJUST-1" not in html
            assert "11.25" not in html


def test_inbox_statement_does_not_reveal_an_unsent_exclusion_and_summary_keeps_whole_bills(render_html):
    zev = factories.ZevFactory(invoice_language="en")
    member = factories.ParticipantFactory(zev=zev)
    included = bill(member, date(2026, 1, 1), date(2026, 1, 31))
    bill(member, date(2026, 12, 1), date(2027, 1, 31), InvoiceStatus.APPROVED)
    other = factories.ParticipantFactory(zev=zev)
    bill(other, date(2025, 12, 1), date(2026, 1, 31))
    sent = generate_annual_statement_pdf(member, zev, 2026, sent_only=True)
    statement = generate_annual_statement_pdf(member, zev, 2026)
    summary = generate_financial_summary_pdf(zev, member, 2026)
    assert included.invoice_number in sent and "spanning calendar years" not in sent
    assert "spanning calendar years" in statement and included.invoice_number in statement
    assert "spanning calendar years" in summary and "11.25" in summary and "22.50" not in summary
    assert statement_participant_ids(zev, 2026) == summary_participant_ids(zev, 2026) == {member.pk}


@pytest.mark.slow
def test_statement_pdf_discloses_crossing_period_alongside_whole_invoice_and_total():
    zev = factories.ZevFactory(invoice_language="en")
    member = factories.ParticipantFactory(zev=zev)
    crossing = bill(member, date(2025, 12, 15), date(2026, 1, 14))
    included = bill(member, date(2026, 1, 15), date(2026, 1, 31))

    pdf = generate_annual_statement_pdf(member, zev, 2026)
    text = " ".join(" ".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages).split())
    assert "bills spanning calendar years" in text
    assert included.invoice_number in text and crossing.invoice_number not in text
    assert "42.00" in text and "84.00" not in text


def test_a_bill_spanning_the_entire_year_counts_only_in_a_range_containing_both_ends():
    member = factories.ParticipantFactory()
    start, end = date(2025, 12, 31), date(2027, 1, 1)
    crossing = bill(member, start, end, InvoiceStatus.PAID)
    for year in (2025, 2026, 2027):
        assert annual_invoices(member.zev, year, member) == ([], [crossing])
    assert list(billed_invoices(member.zev, start, end, member)) == [crossing]
