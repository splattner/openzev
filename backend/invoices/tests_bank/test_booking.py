from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.utils import timezone

from notifications.models import Notification
from testing import camt, factories

from ..admin import PaymentInline
from ..bank_reconciliation import BankTransactionError, assign_transaction, dismiss_transaction
from ..models import BankImport, BankTransaction, Invoice, InvoiceStatus, Payment
from ..test_helpers import issued_invoice, payable_participant, payable_zev
from ..workflow import InvoiceWorkflowError, delete_payment, record_payment
from .helpers import Reason, Status, bank_file, transaction_of

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("version", ["04", "08"])
@pytest.mark.parametrize("iban, scheme", [(camt.IBAN, "SCOR"), (camt.QR_IBAN, "QRR")])
def test_a_payment_with_the_reference_settles_the_invoice(owner, version, iban, scheme):
    zev = payable_zev(owner, iban=iban)
    invoice = issued_invoice(payable_participant(zev), "100.00")
    assert invoice.reference_type == scheme

    booked = []
    outcome = bank_file(zev, camt.payment(
        "100.00", account=iban, version=version, reference=invoice.payment_reference, debtor="Anna Muster",
    ), record=booked.append)

    invoice.refresh_from_db()
    payment = invoice.payments.get()
    row = transaction_of(zev)
    assert invoice.status == InvoiceStatus.PAID
    assert (payment.amount_chf, payment.paid_on, payment.source) == (
        Decimal("100.00"), date(2026, 3, 10), Payment.Source.BANK_FILE,
    )
    assert (payment.bank_transaction, payment.created_by) == (row, owner)
    assert (row.status, row.reason) == (Status.BOOKED, "")
    assert outcome.bank_import.booked_count == 1
    assert [(booking.invoice.pk, booking.taken_back) for booking in booked] == [(invoice.pk, False)]


def test_a_batch_settles_several_invoices(zev):
    invoices = [issued_invoice(payable_participant(zev, first=name), "50.00") for name in ("Anna", "Beat")]
    outcome = bank_file(zev, camt.notification(camt.entry(
        "100.00", *(camt.detail("50.00", reference=i.payment_reference) for i in invoices), batch=2,
    )))
    assert outcome.bank_import.booked_count == 2
    assert set(Invoice.objects.filter(pk__in=[i.pk for i in invoices]).values_list("status", flat=True)) == {"paid"}


def test_a_partial_payment_leaves_the_invoice_open_until_the_rest_arrives(zev, invoice):
    bank_file(zev, camt.payment("40.00", reference=invoice.payment_reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT

    bank_file(zev, camt.payment("60.00", reference=invoice.payment_reference, booked="2026-03-20"))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID
    assert invoice.payments.count() == 2


def test_an_overpayment_settles_the_invoice_and_keeps_the_rest_open(zev, invoice):
    result = bank_file(zev, camt.payment("130.00", reference=invoice.payment_reference)).bank_import
    assert (result.booked_count, result.review_count, result.duplicate_count) == (1, 1, 0)
    invoice.refresh_from_db()
    row = transaction_of(zev)
    assert invoice.status == InvoiceStatus.PAID
    assert invoice.payments.get().amount_chf == Decimal("100.00")
    assert (row.status, row.reason, row.remaining()) == (Status.OPEN, Reason.OVERPAID, Decimal("30.00"))


def test_an_earlier_overpayment_booked_now_is_not_a_duplicate(zev):
    invoice = issued_invoice(payable_participant(zev), status=InvoiceStatus.APPROVED)
    content = camt.payment("130.00", reference=invoice.payment_reference)
    bank_file(zev, content)
    Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.SENT)
    result = bank_file(zev, content).bank_import
    assert (result.booked_count, result.review_count, result.duplicate_count) == (1, 1, 0)
    repeated = bank_file(zev, content).bank_import
    assert (repeated.booked_count, repeated.review_count, repeated.duplicate_count) == (0, 0, 1)


def test_an_interrupted_import_keeps_its_progress_and_retries_only_unfinished_work(zev, invoice):
    content = camt.notification(*(
        camt.entry("50.00", camt.detail("50.00", number=number, reference=invoice.payment_reference))
        for number in ("TX-1", "TX-2")
    ))
    with pytest.raises(RuntimeError, match="audit down"):
        bank_file(zev, content, record=mock.Mock(side_effect=[None, RuntimeError("audit down")]))
    interrupted = BankImport.objects.get()
    assert (interrupted.booked_count, interrupted.review_count) == (1, 1)
    assert invoice.payments.count() == 1
    retry = bank_file(zev, content).bank_import
    assert (retry.booked_count, retry.duplicate_count) == (1, 1)
    assert invoice.payments.count() == 2


def test_a_retry_notifies_the_invoice_paid_before_interruption(zev, django_capture_on_commit_callbacks):
    member = payable_participant(zev, user=factories.ParticipantUserFactory())
    first = issued_invoice(member)
    second = issued_invoice(payable_participant(zev, first="Beat"))
    content = camt.notification(
        camt.entry("100.00", camt.detail(reference=first.payment_reference), booked="2026-03-10"),
        camt.entry("100.00", camt.detail(reference=second.payment_reference), booked="2026-03-11"),
    )
    notices = Notification.objects.filter(recipient=member.user, type="invoice.paid", target_id=str(first.pk))
    with pytest.raises(RuntimeError, match="audit down"):
        bank_file(zev, content, record=mock.Mock(side_effect=[None, RuntimeError("audit down")]))
    assert first.payments.get().paid_notice_pending
    assert not notices.exists()
    with django_capture_on_commit_callbacks(execute=True):
        bank_file(zev, content)
        bank_file(zev, content)
    assert notices.count() == 1
    assert not first.payments.get().paid_notice_pending


def test_a_payment_after_a_manual_one_books_only_what_is_missing(zev, invoice):
    record_payment(invoice, amount_chf=Decimal("70.00"), paid_on=date(2026, 3, 1))
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID
    assert transaction_of(zev).remaining() == Decimal("70.00")


def test_applied_credit_counts_as_paid(zev, invoice):
    Invoice.objects.filter(pk=invoice.pk).update(credit_applied_chf=Decimal("25.00"))
    bank_file(zev, camt.payment("75.00", reference=invoice.payment_reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID


@pytest.mark.parametrize("status, reason", [
    (InvoiceStatus.DRAFT, Reason.INVOICE_NOT_SENT),
    (InvoiceStatus.APPROVED, Reason.INVOICE_NOT_SENT),
    (InvoiceStatus.PAID, Reason.INVOICE_PAID),
    (InvoiceStatus.CANCELLED, Reason.INVOICE_CANCELLED),
])
def test_an_invoice_that_takes_no_payment_leaves_it_open(zev, status, reason):
    invoice = issued_invoice(payable_participant(zev), status=status)
    outcome = bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    row = transaction_of(zev)
    assert (row.status, row.reason) == (Status.OPEN, reason)
    assert not Payment.objects.exists()
    assert outcome.bank_import.review_count == 1


def test_an_invoice_covered_by_credit_takes_no_payment(zev, invoice):
    Invoice.objects.filter(pk=invoice.pk).update(credit_applied_chf=Decimal("100.00"))
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    assert transaction_of(zev).reason == Reason.NOTHING_TO_COLLECT


def test_a_payment_without_a_usable_reference_waits_with_its_reason(zev, invoice):
    bank_file(zev, camt.notification(
        camt.entry("1.00", camt.detail("1.00", text="Miete")),
        camt.entry("2.00", camt.detail("2.00", reference="RF18539007547034")),
        camt.entry("3.00", batch=3),
        camt.entry("4.00", camt.detail("4.00", currency="EUR", reference=invoice.payment_reference), currency="EUR"),
    ))
    assert dict(BankTransaction.objects.values_list("amount", "reason")) == {
        Decimal("1.00"): Reason.NO_REFERENCE,
        Decimal("2.00"): Reason.UNKNOWN_REFERENCE,
        Decimal("3.00"): Reason.BATCH_WITHOUT_DETAILS,
        Decimal("4.00"): Reason.FOREIGN_CURRENCY,
    }
    assert not Payment.objects.exists()


def test_a_payment_dated_in_the_future_waits_for_its_day(zev, invoice):
    tomorrow = timezone.localdate() + timedelta(days=1)
    content = camt.payment("100.00", reference=invoice.payment_reference, booked=tomorrow.isoformat())
    bank_file(zev, content)
    assert transaction_of(zev).reason == Reason.FUTURE_DATED

    with mock.patch("django.utils.timezone.localdate", return_value=tomorrow):
        bank_file(zev, content)
    assert transaction_of(zev).status == Status.BOOKED


def test_a_waiting_payment_is_tried_again_with_the_next_file(zev):
    draft = issued_invoice(payable_participant(zev), status=InvoiceStatus.APPROVED)
    content = camt.payment("100.00", reference=draft.payment_reference)
    bank_file(zev, content)
    Invoice.objects.filter(pk=draft.pk).update(status=InvoiceStatus.SENT)

    outcome = bank_file(zev, content)

    draft.refresh_from_db()
    assert draft.status == InvoiceStatus.PAID
    assert transaction_of(zev).status == Status.BOOKED
    assert (outcome.bank_import.booked_count, outcome.bank_import.duplicate_count) == (1, 0)


def test_admin_cannot_change_the_bank_link_outside_reconciliation():
    assert "bank_transaction" in PaymentInline.readonly_fields


def test_assigning_a_payment_without_reference(zev, invoice, owner):
    bank_file(zev, camt.payment("100.00", text="Strom"))
    booking = assign_transaction(transaction_of(zev), invoice, user=owner)
    row = transaction_of(zev)
    assert booking.payment.amount_chf == Decimal("100.00")
    assert (row.status, row.reason, row.resolved_by) == (Status.BOOKED, "", owner)


def test_one_payment_can_settle_two_invoices(zev, invoice, owner):
    second = issued_invoice(invoice.participant, "50.00", period=(date(2026, 2, 1), date(2026, 2, 28)))
    bank_file(zev, camt.payment("150.00", reference=invoice.payment_reference))
    assign_transaction(transaction_of(zev), second, user=owner)
    assert transaction_of(zev).status == Status.BOOKED
    assert set(Payment.objects.values_list("amount_chf", flat=True)) == {Decimal("100.00"), Decimal("50.00")}


def test_a_part_of_a_payment_can_be_assigned(zev, invoice, owner):
    bank_file(zev, camt.payment("100.00", text="Strom"))
    assign_transaction(transaction_of(zev), invoice, amount=Decimal("60.00"), user=owner)
    row = transaction_of(zev)
    assert (row.status, row.reason, row.remaining()) == (Status.OPEN, Reason.PARTLY_ASSIGNED, Decimal("40.00"))


def test_removing_a_payment_brings_a_closed_rest_back(zev, invoice, owner):
    bank_file(zev, camt.payment("130.00", reference=invoice.payment_reference))
    dismiss_transaction(transaction_of(zev), note="Rest behalten", user=owner)
    delete_payment(invoice.payments.get())
    row = transaction_of(zev)
    # Without this, CHF 100 would be neither on an invoice nor in the list.
    assert (row.status, row.reason, row.remaining()) == (Status.OPEN, Reason.PAYMENT_REMOVED, Decimal("130.00"))
    assert (row.resolved_by, row.resolved_at, row.note) == (None, None, "")


def test_what_cannot_be_assigned(zev, invoice, owner):
    bank_file(zev, camt.notification(
        camt.entry("20.00", camt.detail("20.00", currency="EUR"), currency="EUR"),
        camt.entry("30.00", camt.detail("30.00")),
    ))
    euro, francs = transaction_of(zev, currency="EUR"), transaction_of(zev, currency="CHF")

    def code_of(*args, **kwargs):
        with pytest.raises(BankTransactionError) as caught:
            assign_transaction(*args, user=owner, **kwargs)
        return caught.value.code

    assert code_of(euro, invoice) == "bank_transaction_not_assignable"
    assert code_of(francs, invoice, amount=Decimal("30.01")) == "bank_transaction_amount_exceeded"
    draft = issued_invoice(invoice.participant, status=InvoiceStatus.DRAFT)
    assert code_of(francs, draft) == "invoice_takes_no_payment"
    dismiss_transaction(francs, user=owner)
    assert code_of(francs, invoice) == "bank_transaction_closed"


def test_dismissing_forgets_the_payer_and_the_next_file_does_not_bring_it_back(zev, owner):
    content = camt.payment("20.00", debtor="Fremde Person", text="Privat")
    bank_file(zev, content)
    dismiss_transaction(transaction_of(zev), note=" Nicht für uns ", user=owner)
    bank_file(zev, content)
    row = transaction_of(zev)
    assert (row.status, row.debtor_name, row.remittance, row.note) == (Status.DISMISSED, "", "", "Nicht für uns")


def test_removing_a_payment_of_a_cancelled_invoice_stays_refused(zev, invoice):
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.CANCELLED)
    with pytest.raises(InvoiceWorkflowError):
        delete_payment(invoice.payments.get())
    assert transaction_of(zev).status == Status.BOOKED


def test_a_matching_manual_part_payment_requires_review(zev, invoice, owner):
    record_payment(invoice, amount_chf=Decimal("60.00"), paid_on=date(2026, 3, 10))
    bank_file(zev, camt.payment("60.00", reference=invoice.payment_reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT
    assert invoice.payments.count() == 1
    row = transaction_of(zev)
    assert row.reason == Reason.POSSIBLE_DUPLICATE
    assert row.remaining() == Decimal("60.00")
    # A manager can still confirm a genuinely separate payment.
    assert assign_transaction(row, invoice, user=owner).payment.amount_chf == Decimal("40.00")
