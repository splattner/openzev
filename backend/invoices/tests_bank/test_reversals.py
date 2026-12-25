from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.utils import timezone

from notifications.models import Notification
from testing import camt, factories
from testing.helpers import zev_manager

from ..bank_reconciliation import BankTransactionError, assign_transaction, dismiss_transaction
from ..models import BankTransaction, Invoice, InvoiceStatus
from ..test_helpers import issued_invoice, payable_participant, payable_zev
from ..workflow import delete_payment, record_payment
from .helpers import Reason, Status, bank_file, returned, transaction_of

pytestmark = pytest.mark.django_db


def test_a_suspected_copy_cannot_absorb_a_reversal(zev, invoice):
    for name in ("Anna Muster", "Muster Anna"):
        bank_file(zev, camt.payment("100", reference=invoice.payment_reference, debtor=name))
    bank_file(zev, returned("100", reference=invoice.payment_reference))
    assert invoice.payments.count() == 1
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_BLOCKED


@pytest.mark.parametrize("reference", ["0" * 27, "mistyped"])
def test_a_placeholder_cannot_reverse_a_manual_assignment(zev, invoice, owner, reference):
    bank_file(zev, camt.payment("100", reference=reference))
    assign_transaction(transaction_of(zev), invoice, user=owner)
    bank_file(zev, returned("100", reference=reference))
    assert invoice.payments.count() == 1
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_UNMATCHED


def test_a_reversal_takes_the_payment_back(zev, invoice):
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    taken_back = []
    outcome = bank_file(
        zev, returned("100.00", reference=invoice.payment_reference), record=taken_back.append,
    )

    invoice.refresh_from_db()
    credit, reversal = BankTransaction.objects.order_by("is_reversal")
    assert invoice.status == InvoiceStatus.SENT
    assert not invoice.payments.exists()
    assert (credit.status, credit.reason, reversal.status) == (Status.REVERSED, "", Status.BOOKED)
    assert reversal.reverses == credit
    assert outcome.bank_import.reversed_count == 1
    assert [(b.taken_back, b.before_status, b.invoice.status) for b in taken_back] == [(True, "paid", "sent")]


def test_a_payment_and_its_reversal_in_one_file_cancel_out(zev, invoice):
    reference = invoice.payment_reference
    bank_file(zev, camt.notification(
        camt.entry("100.00", camt.detail("100.00", reference=reference, direction="DBIT"), direction="DBIT", reversal=True),
        camt.entry("100.00", camt.detail("100.00", reference=reference)),
    ))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT
    assert not BankTransaction.objects.filter(status=Status.OPEN).exists()


def test_a_replacement_after_a_reversal_is_booked_even_if_the_file_is_unsorted(zev, invoice):
    reference = invoice.payment_reference
    content = camt.notification(
        camt.entry("100.00", camt.detail(reference=reference, number="TX-2"), booked="2026-03-12"),
        camt.entry("100.00", camt.detail(reference=reference, number="TX-1"), booked="2026-03-10"),
        camt.entry("100.00", camt.detail(reference=reference, direction="DBIT"),
                   direction="DBIT", reversal=True, booked="2026-03-11"),
    )
    bank_file(zev, content)
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID
    assert invoice.payments.get().paid_on == date(2026, 3, 12)
    assert not zev.bank_transactions.filter(status=Status.OPEN).exists()


@pytest.mark.parametrize("separate_file", [True, False])
def test_a_same_day_replacement_is_reconsidered_after_a_return(zev, invoice, separate_file):
    ref = invoice.payment_reference
    bank_file(zev, camt.payment("100.00", reference=ref, booked="2026-03-10"))
    replacement = camt.entry("80.00", camt.detail("80.00", reference=ref), booked="2026-03-11")
    reversal = camt.entry("100.00", camt.detail(reference=ref, direction="DBIT"),
                          booked="2026-03-11", direction="DBIT", reversal=True)
    if separate_file:
        bank_file(zev, camt.notification(replacement))
    content = camt.notification(reversal) if separate_file else camt.notification(replacement, reversal)
    result = bank_file(zev, content).bank_import
    assert (result.reversed_count, result.booked_count, result.review_count) == (1, 1, 0)
    assert invoice.payments.get().amount_chf == Decimal("80.00")


def test_a_future_reversal_waits_until_its_booking_date(zev, invoice):
    tomorrow = timezone.localdate() + timedelta(days=1)
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    content = returned("100.00", reference=invoice.payment_reference, booked=tomorrow.isoformat())
    bank_file(zev, content)
    assert transaction_of(zev, is_reversal=True).reason == Reason.FUTURE_DATED
    assert invoice.payments.exists()
    with mock.patch("django.utils.timezone.localdate", return_value=tomorrow):
        bank_file(zev, content)
    assert not invoice.payments.exists()
    assert transaction_of(zev, is_reversal=True).status == Status.BOOKED


def test_a_reversal_of_equal_credits_used_on_different_invoices_waits_for_review(zev, invoice, owner):
    other = issued_invoice(payable_participant(zev, first="Beat"))
    for number in ("TX-1", "TX-2"):
        bank_file(zev, camt.payment("100.00", number=number, reference=invoice.payment_reference))
    assign_transaction(transaction_of(zev, status=Status.OPEN), other, user=owner)
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_BLOCKED
    assert invoice.payments.exists() and other.payments.exists()
    delete_payment(other.payments.get())
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert transaction_of(zev, is_reversal=True).status == Status.BOOKED
    assert invoice.payments.exists() and not other.payments.exists()


def test_only_a_payment_still_settled_after_import_notifies_the_participant(zev, django_capture_on_commit_callbacks):
    member = payable_participant(zev, user=factories.ParticipantUserFactory())
    invoice = issued_invoice(member)
    reference = invoice.payment_reference
    notices = Notification.objects.filter(recipient=member.user, type="invoice.paid", target_id=str(invoice.pk))
    with django_capture_on_commit_callbacks(execute=True):
        bank_file(zev, camt.notification(
            camt.entry("100.00", camt.detail(reference=reference, number="TX-1")),
            camt.entry("100.00", camt.detail(reference=reference, direction="DBIT"), direction="DBIT", reversal=True),
        ))
    assert not notices.exists()
    with django_capture_on_commit_callbacks(execute=True):
        bank_file(zev, camt.payment("100.00", reference=reference, number="TX-2", booked="2026-03-12"))
    assert notices.count() == 1


def test_the_reversal_of_a_double_payment_leaves_the_first_one(zev, invoice):
    reference = invoice.payment_reference
    bank_file(zev, camt.payment("100.00", reference=reference, booked="2026-03-10"))
    bank_file(zev, camt.payment("100.00", reference=reference, booked="2026-03-11"))
    bank_file(zev, returned("100.00", reference=reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID
    assert invoice.payments.count() == 1


def test_a_reversal_cannot_take_a_payment_from_another_account(zev, invoice):
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    zev.bank_transactions.update(account=camt.QR_IBAN)
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_UNMATCHED
    assert invoice.payments.count() == 1


def test_a_reversal_does_not_release_a_shared_credit_to_another_community(owner, zev, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    other = issued_invoice(payable_participant(neighbour))
    bank_file(neighbour, camt.payment("100.00", number="TX-1"))
    bank_file(zev, camt.payment("100.00", number="TX-1", reference=invoice.payment_reference))
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))

    assert not invoice.payments.exists()
    shared = transaction_of(neighbour)
    assert shared.remaining() == Decimal("0.00")
    with pytest.raises(BankTransactionError) as caught:
        assign_transaction(shared, other, user=owner)
    assert caught.value.code == "bank_transaction_used_elsewhere"


def test_a_reversal_with_a_closed_duplicate_waits_for_review(zev, invoice, owner):
    for number in ("first", "second"):
        bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference, number=number))
    dismiss_transaction(transaction_of(zev, status=Status.OPEN), note="Refunded", user=owner)
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_BLOCKED
    assert invoice.payments.count() == 1


def test_the_reversal_of_a_payment_entered_by_hand_waits_for_a_person(zev, invoice):
    # The manager was faster than the bank file, which then found the invoice paid.
    by_hand = record_payment(invoice, amount_chf=Decimal("100.00"), paid_on=date(2026, 3, 10))["payment"]
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    dismiss_transaction(transaction_of(zev), user=zev_manager(zev))

    content = returned("100.00", reference=invoice.payment_reference)
    bank_file(zev, content)
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_MANUAL

    # Once the manager has removed the payment, the next file closes both sides.
    delete_payment(by_hand)
    bank_file(zev, content)
    assert transaction_of(zev, is_reversal=True).status == Status.BOOKED
    assert transaction_of(zev, is_reversal=False).status == Status.REVERSED


def test_a_reversal_takes_back_a_payment_whose_rest_was_closed(zev, invoice, owner):
    bank_file(zev, camt.payment("130.00", reference=invoice.payment_reference))
    dismiss_transaction(transaction_of(zev), note="Rest behalten", user=owner)
    bank_file(zev, returned("130.00", reference=invoice.payment_reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT
    assert transaction_of(zev, is_reversal=False).status == Status.REVERSED


def test_a_reversal_without_its_payment_waits_and_is_applied_later(zev, invoice):
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert transaction_of(zev).reason == Reason.REVERSAL_UNMATCHED

    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT
    assert transaction_of(zev, is_reversal=True).status == Status.BOOKED


def test_a_reversal_on_a_cancelled_invoice_waits_for_a_person(zev, invoice):
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.CANCELLED)
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert invoice.payments.count() == 1
    assert transaction_of(zev, is_reversal=True).reason == Reason.REVERSAL_BLOCKED
    assert transaction_of(zev, is_reversal=False).status == Status.BOOKED


def test_an_earlier_replacement_precedes_a_later_credit(zev, invoice):
    ref = invoice.payment_reference
    bank_file(zev, camt.payment("100.00", reference=ref, booked="2026-03-10"))
    replacement = camt.entry("80.00", camt.detail("80.00", reference=ref), booked="2026-03-11")
    reversal = camt.entry("100.00", camt.detail(reference=ref, direction="DBIT"),
                          booked="2026-03-11", direction="DBIT", reversal=True)
    newer = camt.entry("100.00", camt.detail("100.00", reference=ref), booked="2026-03-12")
    bank_file(zev, camt.notification(replacement, reversal, newer))
    assert list(invoice.payments.order_by("paid_on").values_list("amount_chf", flat=True)) == [
        Decimal("80.00"), Decimal("20.00"),
    ]
