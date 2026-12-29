"""Reopen exported workbooks and reconcile the numbers as a manager would."""

from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO

import pytest
from django.utils import timezone as django_timezone
from openpyxl import load_workbook

from metering.models import MeterReading
from testing.factories import (
    InvoiceFactory,
    InvoiceItemFactory,
    MeteringPointAssignmentFactory,
    MeteringPointFactory,
    ParticipantFactory,
    TariffFactory,
    ZevFactory,
    assignment_for,
)
from testing.helpers import authenticate
from zev.models import MeteringPointAssignment, ZevAccessGrant

from .engine import generate_invoice
from .models import Charge, Credit, Invoice
from .workflow import (
    apply_open_credits,
    approve_invoice,
    cancel_invoice,
    correct_invoice,
    mark_invoice_paid,
    record_payment,
    refund_credit,
)

URL = "/api/v1/invoices/invoices/ancillary-costs/"
JAN = {"period_start": "2026-01-01", "period_end": "2026-01-31"}


def workbook(client, zev, **params):
    zev.invoice_language = "en"
    zev.save(update_fields=["invoice_language"])
    response = client.get(URL, {"zev_id": zev.pk, **params})
    assert response.status_code == 200
    assert response["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response["Cache-Control"] == "private, no-store"
    assert "attachment" in response["Content-Disposition"]
    assert f'{zev.pk}.xlsx' in response["Content-Disposition"]
    return load_workbook(BytesIO(response.content), data_only=False)


def rows(sheet):
    data = sheet.values
    header = next(row for row in data if "Billed CHF" in row)
    return [dict(zip(header, row)) for row in data if any(value is not None for value in row)]


def billed(participant, amount="100.00", *, status="sent", **fields):
    invoice = InvoiceFactory(
        participant=participant, zev=participant.zev, status=status, total_chf=amount,
        subtotal_chf=amount, **fields,
    )
    InvoiceItemFactory(invoice=invoice, item_type="fee", total_chf=amount, unit="month")
    return invoice


def test_turnover_and_multiple_points_preserve_each_bill_once(owner_client, zev, participant):
    participant.valid_to = date(2026, 1, 15)
    participant.save()
    successor = ParticipantFactory(zev=zev, valid_from=date(2026, 1, 16))
    point = MeteringPointFactory(zev=zev, meter_id="00001", location_description="=1+1", is_active=False)
    for member in (participant, successor):
        MeteringPointAssignmentFactory(
            metering_point=point, participant=member, valid_from=member.valid_from, valid_to=member.valid_to,
        )
    billed(participant, "12.34", recipient={"name": "=SUM(1,2)"}, invoice_number="00042")
    billed(successor, "21.00", recipient={"name": "+Second"})
    other = ParticipantFactory(zev=zev)
    home = assignment_for(other).metering_point
    workshop = assignment_for(other).metering_point
    billed(other, "8.00", total_grid_kwh="1.2345")
    billed(ParticipantFactory(), "999.00")

    book = workbook(owner_client, zev, **JAN)
    summary, period, documents = book.worksheets
    first, second, ambiguous, total, unallocated = rows(summary)
    assert first["Point UUID"] == second["Point UUID"] == str(point.pk)
    assert first["Meter ID"] == "00001"
    assert first["Recipient"] == "=SUM(1,2)"
    assert first["Location"] == "=1+1"
    assert first["Assignment to"].date() == participant.valid_to
    assert second["Assignment from"].date() == successor.valid_from
    assert second["Recipient"] == "+Second"
    assert ambiguous["Note"] == "Multiple points"
    assert ambiguous["Point UUID"] is None
    assert ambiguous["Assignment from"] is None
    assert home.meter_id in ambiguous["Points to check"] and workshop.meter_id in ambiguous["Points to check"]
    assert unallocated["Billed CHF"] == ambiguous["Billed CHF"] == 8
    assert unallocated["Grid kWh"] == 1.2345
    assert total["Billed CHF"] == rows(period)[-2]["Billed CHF"] == rows(documents)[-1]["Billed CHF"] == 41.34
    assert len(rows(documents)) == 4
    assert "00042" in [r["Document number"] for r in rows(documents)]
    for sheet in book:
        assert all(cell.data_type != "f" for row in sheet for cell in row)
    assert summary["C7"].data_type == "n"
    assert "Of which unallocated (1) CHF 8.00" in summary["A2"].value
    assert period.auto_filter.ref == "A1:V4"
    # A blank row keeps the totals out of a filter that extends over adjoining rows.
    assert {cell.value for cell in period[5]} == {None}
    assert period["A6"].value == "Total for all rows"


@pytest.mark.parametrize("unit,conflict,note", [
    ({}, False, None),
    ({"meter_type": "bidirectional"}, False, None),
    (None, False, None),
    ({"valid_from": date(2026, 1, 2)}, False, "Assignment gap"),
    ({}, True, "Conflicting assignments"),
])
def test_production_point_is_no_second_unit(owner_client, zev, participant, unit, conflict, note):
    pv = assignment_for(participant, meter_type="production").metering_point
    home = assignment_for(participant, **unit).metering_point if unit is not None else pv
    if conflict:
        # Model legacy overlaps that bypassed assignment validation.
        MeteringPointAssignment.objects.bulk_create([MeteringPointAssignment(
            metering_point=pv, participant=ParticipantFactory(zev=zev), valid_from=date(2026, 1, 20),
        )])
    billed(participant, "8.00")
    record, total, *unallocated = rows(workbook(owner_client, zev, **JAN).active)
    assert record["Note"] == note
    assert record["Billed CHF"] == total["Billed CHF"] == 8
    assert record["Point UUID"] == (None if note else str(home.pk))
    assert [row["Billed CHF"] for row in unallocated] == ([8] if note else [])
    if note:
        assert home.meter_id in record["Points to check"] and pv.meter_id in record["Points to check"]


def test_generated_invoice_across_meter_replacement(owner_client, zev, participant):
    assignment_for(participant, valid_to=date(2026, 1, 15))
    assignment_for(participant, valid_from=date(2026, 1, 16))
    TariffFactory(
        zev=zev, category="metering", billing_mode="monthly_fee", energy_type=None, fixed_price_chf=Decimal("10"),
    )
    Charge.objects.create(zev=zev, description="Postage", amount_chf=Decimal("15"), charge_date=date(2026, 1, 5))
    invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
    approve_invoice(invoice)

    summary, period, documents = workbook(owner_client, zev, **JAN).worksheets
    for sheet in (summary, period):
        record, total, unallocated = rows(sheet)
        assert record["Note"] == "Multiple points"
        assert record["Billed CHF"] == total["Billed CHF"] == unallocated["Billed CHF"] == 25
    assert rows(period)[0]["Fixed charges and discounts CHF"] == 10
    assert rows(period)[0]["One-off charges CHF"] == 15
    bill, total = rows(documents)
    assert bill["Billed CHF"] == total["Billed CHF"] == 25


@pytest.mark.parametrize("invoice_recipient,credit_recipient", [
    ({"name": 42}, {}),
    ({}, ["invalid"]),
])
def test_invalid_recipient_snapshots_leave_names_blank(
    owner_client, zev, participant, invoice_recipient, credit_recipient,
):
    assignment_for(participant)
    invoice = billed(participant, recipient=invoice_recipient)
    Credit.objects.create(
        credit_number="001", source_invoice=invoice, zev=zev, participant=participant, kind="adjustment",
        amount_chf="15", vat_mode="not_registered", recipient=credit_recipient,
    )

    for sheet in workbook(owner_client, zev, **JAN):
        *records, total = rows(sheet)
        assert all(record["Recipient"] is None for record in records)
        assert total["Billed CHF"] == 85


def test_adjustment_follows_source_even_after_application_and_release(owner_client, zev, participant):
    assignment_for(participant)
    source = billed(participant, approved_at=django_timezone.now())
    mark_invoice_paid(source)
    note = correct_invoice(source, kind="adjustment", amount_chf=Decimal("15"), reason="Correction")["credit"]
    Credit.objects.filter(pk=note.pk).update(created_at=datetime(2027, 1, 10, tzinfo=timezone.utc))
    target = billed(
        participant, "40", period_start=date(2026, 2, 1), period_end=date(2026, 2, 28),
        approved_at=django_timezone.now(),
    )
    assert apply_open_credits(target) == 15

    january = workbook(owner_client, zev, **JAN)
    assert all(rows(sheet)[-1]["Billed CHF"] == 85 for sheet in january)
    used = rows(january.worksheets[-1])[1]
    assert used["Credit status"] == "Used" and used["Remaining CHF"] == 0
    book = workbook(owner_client, zev, year=2026)
    summary, periods, documents = book.worksheets
    jan, feb, period_total = rows(periods)
    assert len(rows(summary)) == 2
    invoice, adjustment, applied, total = rows(documents)
    assert invoice["Payments CHF"] == 100
    assert adjustment["Source invoice"] == source.invoice_number
    assert adjustment["Document date"].year == 2027
    assert adjustment["Billed CHF"] == -15
    assert adjustment["Local kWh"] is None and adjustment["Fixed charges and discounts CHF"] is None
    assert "no kWh or tariff breakdown" in adjustment["Note"]
    assert rows(summary)[0]["Note"] == adjustment["Note"]
    assert applied["Credit applied CHF"] == 15
    assert applied["Billed CHF"] == 40
    assert jan["From"].month == 1 and feb["From"].month == 2
    assert jan["Billed CHF"] + feb["Billed CHF"] == period_total["Billed CHF"] == total["Billed CHF"] == 125
    assert rows(summary)[-1]["Billed CHF"] == 125

    cancel_invoice(target)
    book = workbook(owner_client, zev, year=2026)
    assert rows(book.worksheets[-1])[-1]["Billed CHF"] == 85
    released = rows(workbook(owner_client, zev, **JAN).worksheets[-1])[1]
    assert released["Credit status"] == "Open" and released["Remaining CHF"] == 15

    refund_credit(note, expected_remaining_chf=Decimal("15.00"), expected_refunded_chf=Decimal("0"), refunded_on=django_timezone.localdate())
    _, refunded, total = rows(workbook(owner_client, zev, **JAN).worksheets[-1])
    assert refunded["Credit status"] == "Refunded" and refunded["Remaining CHF"] == 0
    assert refunded["Refunded CHF"] == 15 and total["Billed CHF"] == 85


def test_later_credit_disclosed_once_in_issue_period(owner_client, zev, participant):
    assignment_for(participant)
    source = billed(participant, invoice_date=date(2026, 2, 4), approved_at=django_timezone.now())
    note = Credit.objects.create(
        credit_number="C1", source_invoice=source, zev=zev, participant=participant, kind="adjustment",
        amount_chf="15", vat_mode="not_registered",
    )
    Credit.objects.filter(pk=note.pk).update(created_at=datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
    later = workbook(owner_client, zev, year=2027)
    correction, total = rows(later["Reconciliation"])
    assert correction["Document date"].date() == date(2027, 1, 1)
    assert correction["Source invoice"] == source.invoice_number
    assert correction["From"].date() == source.period_start
    assert correction["Excluded because"] == "Credit for another period"
    assert correction["Face amount CHF"] == 15
    assert correction["Billed CHF"] == total["Billed CHF"] == 0
    assert "Credit for another period (1)" in later.active["A2"].value

    both = workbook(owner_client, zev, period_start="2026-01-01", period_end="2027-06-30")
    bill, correction, total = rows(both["Reconciliation"])
    assert bill["Document date"].date() == source.invoice_date
    assert correction["Billed CHF"] == -15 and total["Billed CHF"] == 85


def test_property_year_separates_assignment_dates_and_mixed_vat(owner_client, zev, participant):
    assignment_for(participant)
    billed(participant, embedded_vat_chf="7.49")
    february = billed(participant, period_start=date(2026, 2, 1), period_end=date(2026, 2, 28))
    Invoice.objects.filter(pk=february.pk).update(vat_chf="8.10", total_chf="108.10")
    summary, periods, _ = workbook(owner_client, zev, period_start="2025-07-01", period_end="2026-06-30").worksheets
    record, total = rows(summary)
    assert record["Assignment to"].date() == date(2026, 6, 30)
    jan, feb, totals = rows(periods)
    assert jan["From"].date() == date(2026, 1, 1) and feb["To"].date() == date(2026, 2, 28)
    assert feb["Recorded embedded VAT CHF"] is None
    assert totals["Recorded embedded VAT CHF"] == 7.49
    assert totals["Added VAT CHF"] == 8.10
    assert total["Billed CHF"] == totals["Billed CHF"] == 208.10


def test_reversal_excludes_prior_adjustment_and_counts_only_issued_replacement(owner_client, zev, participant):
    original = billed(participant, approved_at=django_timezone.now())
    record_payment(original, amount_chf=Decimal("60"), paid_on=django_timezone.localdate())
    correct_invoice(original, kind="adjustment", amount_chf=Decimal("5"), reason="Adjustment")
    correct_invoice(original, kind="reversal", reason="Reversal")
    draft = billed(participant, "75", status="draft")
    book = workbook(owner_client, zev, year=2026)
    assert len(book.worksheets) == 3
    history = rows(book.worksheets[-1])
    assert [r["Status / type"] for r in history[:-1]] == ["Cancelled", "Partial credit", "Reversal", "Draft"]
    assert history[2]["Face amount CHF"] == 55
    assert history[3]["Document number"] == draft.invoice_number
    assert all(r["Billed CHF"] == 0 for r in history)
    Invoice.objects.filter(pk=draft.pk).update(status="approved")
    book = workbook(owner_client, zev, year=2026)
    assert rows(book.worksheets[-1])[-1]["Billed CHF"] == 75


@pytest.mark.parametrize("inclusive", [False, True])
def test_frozen_components_and_credit_rounding(owner_client, zev, participant, inclusive):
    assignment_for(participant)
    invoice = InvoiceFactory(
        zev=zev, participant=participant, status="sent", total_local_kwh="3.1234", total_grid_kwh="2",
        subtotal_chf="100.02", vat_chf="0" if inclusive else "8.10", embedded_vat_chf="7.49" if inclusive else None,
        rounding_chf="-0.02", total_chf="100" if inclusive else "108.10",
    )
    for kind, category, amount, sold in (
        ("local_energy", "energy", "30", False), ("local_energy", "levies", "4", False),
        ("local_energy", "energy", "-5", True), ("grid_energy", "energy", "60", None),
        ("fee", "metering", "10", None), ("credit", "energy", "-1", None),
        ("feed_in", "energy", "-2", None), ("fee", "other", "4.02", None),
    ):
        InvoiceItemFactory(
            invoice=invoice, item_type=kind, tariff_category=category, total_chf=amount,
            unit="flat" if category == "other" else "kWh", is_local_sale=sold,
        )
    credit = Credit.objects.create(
        credit_number="001", source_invoice=invoice, zev=zev, participant=participant, kind="adjustment",
        amount_chf="5.05", rounding_chf="0.02", vat_chf="0" if inclusive else "0.38",
        embedded_vat_chf="0.38" if inclusive else None, vat_mode="inclusive" if inclusive else "registered",
    )
    credit.refresh_from_db()
    book = workbook(owner_client, zev, year=2026)
    for sheet in book.worksheets[1:]:
        totals = rows(sheet)[-1]
        assert totals["Local kWh"] == 3.1234 and totals["Grid kWh"] == 2
        assert totals["Local purchase CHF"] == 34 and totals["Grid purchase CHF"] == 60
        assert totals["Fixed charges and discounts CHF"] == 9 and totals["One-off charges CHF"] == 4.02
        assert totals["Local sale CHF"] == -5 and totals["Feed-in CHF"] == -2
        assert totals["Rounding CHF"] == -0.04
        assert totals["Added VAT CHF"] == (0 if inclusive else 7.72)
        assert totals["Recorded embedded VAT CHF"] == (7.11 if inclusive else None)
        assert totals["Net correction CHF"] == (-5.03 if inclusive else -4.65)
        assert Decimal(str(totals["Billed CHF"])) == invoice.total_chf - credit.amount_chf


def test_negative_prices_and_edited_source_data(owner_client, zev, participant):
    point = assignment_for(participant).metering_point
    reading = MeterReading.objects.create(
        metering_point=point, timestamp=datetime(2026, 1, 12, tzinfo=timezone.utc), energy_kwh="3.1234",
    )
    invoice = InvoiceFactory(
        zev=zev, participant=participant, status="sent", recipient={"name": "Original name"},
        total_local_kwh="3.1234", subtotal_chf="1", total_chf="1",
    )
    InvoiceItemFactory(invoice=invoice, unit_price_chf="-0.02", total_chf="-2", is_local_sale=False)
    InvoiceItemFactory(invoice=invoice, unit_price_chf="-0.03", total_chf="3", is_local_sale=True)
    reading.energy_kwh = "999"
    reading.save()
    participant.first_name = "Changed"
    participant.save()
    point.location_description = "Renamed"
    point.save()

    book = workbook(owner_client, zev, **JAN)
    record = rows(book.active)[0]
    assert record["Recipient"] == "Original name"
    assert record["Location"] == "Renamed"
    assert record["Point UUID"] == str(point.pk)
    assert record["Local kWh"] == 3.1234
    assert rows(book["Periods"])[0]["Local purchase CHF"] == -2
    assert record["Local sale CHF"] == 3
    assert record["Billed CHF"] == 1
    assert record["Note"] is None


@pytest.mark.parametrize("same_holder", [False, True])
def test_adjacent_windows_and_overlaps(owner_client, zev, participant, same_holder):
    point = assignment_for(participant, valid_to=date(2026, 1, 15)).metering_point
    MeteringPointAssignmentFactory(
        metering_point=point, participant=participant, valid_from=date(2026, 1, 16),
    )
    billed(participant)
    record, total = rows(workbook(owner_client, zev, **JAN).active)
    assert record["Point UUID"] == str(point.pk)
    assert record["Billed CHF"] == total["Billed CHF"] == 100
    # Model legacy overlaps that bypassed assignment validation.
    MeteringPointAssignment.objects.bulk_create([MeteringPointAssignment(
        metering_point=point, participant=participant if same_holder else ParticipantFactory(zev=zev),
        valid_from=date(2026, 1, 20), valid_to=date(2026, 1, 22),
    )])
    record, total, unallocated = rows(workbook(owner_client, zev, **JAN).active)
    assert record["Note"] == "Conflicting assignments"
    assert record["Point UUID"] is None
    assert record["Billed CHF"] == total["Billed CHF"] == unallocated["Billed CHF"] == 100


def test_return_to_same_point_after_community_use(owner_client, zev, participant):
    point = assignment_for(participant, valid_to=date(2026, 1, 10)).metering_point
    MeteringPointAssignmentFactory(
        metering_point=point, participant=participant, allocation_mode="community",
        valid_from=date(2026, 1, 11), valid_to=date(2026, 1, 20),
    )
    MeteringPointAssignmentFactory(metering_point=point, participant=participant, valid_from=date(2026, 1, 21))
    billed(participant)
    record, total, unresolved = rows(workbook(owner_client, zev, **JAN).active)
    assert record["Note"] == "Assignment gap"
    assert record["Point UUID"] is None and point.meter_id in record["Points to check"]
    assert unresolved["Billed CHF"] == total["Billed CHF"] == 100


def test_crossing_and_gaps_are_visible(owner_client, zev, participant):
    assignment_for(participant, valid_from=date(2026, 1, 2))
    billed(participant, "29")
    billed(participant, "21", period_start=date(2026, 12, 1), period_end=date(2027, 1, 31))
    book = workbook(owner_client, zev, year=2026)
    assert rows(book.worksheets[0])[0]["Note"] == "Assignment gap"
    assert rows(book.worksheets[-1])[1]["Excluded because"] == "Crosses date range"
    assert rows(book.worksheets[-1])[-1]["Billed CHF"] == 29
    crossing_only = workbook(owner_client, zev, year=2027)
    warning = crossing_only.active["A2"].value
    assert "Partial total" in warning and "1 (face value CHF 21.00)" in warning
    assert rows(crossing_only.active)[0]["Billed CHF"] == 0
    exact = workbook(owner_client, zev, period_start="2026-12-01", period_end="2027-01-31")
    assert rows(exact.active)[-1]["Billed CHF"] == 21


def test_community_holder_and_missing_lines(owner_client, zev, participant):
    assignment = assignment_for(participant)
    assignment.allocation_mode = "community"
    assignment.save()
    InvoiceFactory(zev=zev, participant=participant, status="approved", subtotal_chf="-5", total_chf="-5")
    book = workbook(owner_client, zev, year=2026)
    record = rows(book.worksheets[0])[0]
    assert record["Note"] == "No personal point · Line discrepancy"
    assert rows(book["Periods"])[0]["Unclassified CHF"] == record["Billed CHF"] == -5


@pytest.mark.django_db(transaction=True)
def test_overlaps_and_sourceless_credit_in_report_transaction(owner_client, zev, participant):
    # Let the export open its own snapshot as it does on a live PostgreSQL request.
    assignment_for(participant)
    billed(participant, "20")
    second = InvoiceFactory(
        zev=zev, participant=participant, status="sent", period_start=date(2026, 1, 15),
        subtotal_chf="-3", total_chf="-3",
    )
    InvoiceItemFactory(invoice=second, total_chf="-3", is_local_sale=None)
    note = Credit.objects.create(
        credit_number="00003", zev=zev, participant=participant, kind="adjustment",
        amount_chf="2", vat_mode="not_registered",
    )
    Credit.objects.filter(pk=note.pk).update(created_at=datetime(2026, 1, 20, tzinfo=timezone.utc))

    summary, periods, reconciliation = workbook(owner_client, zev, **JAN).worksheets
    first, overlap, orphan, total = rows(reconciliation)
    assert "Overlapping invoices (2)" in summary["A2"].value
    assert first["Note"] == "Overlapping invoices"
    assert overlap["Note"] == "Direction inferred from sign · Overlapping invoices"
    assert overlap["Local sale CHF"] == -3
    assert orphan["Excluded because"] == "Missing source invoice"
    assert orphan["Face amount CHF"] == 2 and orphan["Billed CHF"] == 0
    assert rows(periods)[-1]["Billed CHF"] == 17
    assert rows(summary)[-1]["Billed CHF"] == total["Billed CHF"] == 17


@pytest.mark.parametrize("lang,title", [
    ("de", "Verrechnete Stromkosten"), ("en", "Billed electricity costs"),
    ("fr", "Électricité facturée"), ("it", "Elettricità fatturata"),
])
def test_empty_localized_workbook(admin_client, zev, lang, title):
    zev.invoice_language = lang
    zev.save()
    response = admin_client.get(URL, {"zev_id": zev.pk, "year": 2026})
    book = load_workbook(BytesIO(response.content))
    assert book.sheetnames[0] == title
    assert len(book.worksheets) == 3
    assert book.active["C7"].value == 0


def test_permissions_and_dates(zev, participant, owner_client, participant_user, participant_client, api_client):
    participant.user = participant_user
    participant.save()
    params = {"zev_id": zev.pk, "year": 2026}
    assert api_client.get(URL, params).status_code == 401
    assert participant_client.get(URL, params).status_code == 403
    assert owner_client.get(URL, {**params, "zev_id": ZevFactory().pk}).status_code == 403
    assert owner_client.get(URL, {**params, "zev_id": "bad"}).status_code == 404
    for invalid in ({}, {"year": 1899}, {"year": 9999}, {"year": "bad"}, {"year": 2026, **JAN},
                    {**JAN, "period_end": "2031-01-05"}, {**JAN, "period_start": "20260101"},
                    {"period_end": "2026-01-01"}, {**JAN, "period_start": "2026-02-01"}):
        assert owner_client.get(URL, {"zev_id": zev.pk, **invalid}).status_code == 400
    ZevAccessGrant.objects.create(zev=zev, user=participant_user, role="viewer")
    # Promotion to independent access revokes the participant's previous session.
    assert participant_client.get(URL, params).status_code == 401
    authenticate(participant_client, participant_user)
    zev.disabled_at = django_timezone.now()
    zev.save()
    assert participant_client.get(URL, params).status_code == 200
