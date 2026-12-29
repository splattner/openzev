from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection, transaction
from django.utils import timezone

from testing import camt
from testing.postgres import blocked_call
from zev.retention import anonymize_locked

from ..bank_balances import BankSnapshot
from ..bank_reconciliation import BankTransactionError, assign_transaction, dismiss_transaction
from ..camt054 import Camt054Error
from ..models import BankImport, BankTransaction, InvoiceStatus, Payment
from ..test_helpers import issued_invoice, payable_participant, payable_zev
from ..workflow import delete_payment
from .helpers import (
    Reason,
    Status,
    _entry_of_the_day,
    _single_payment_without_a_transaction_number,
    bank_file,
    transaction_of,
)

pytestmark = pytest.mark.django_db


def test_importing_a_file_twice_books_nothing_twice(zev, invoice):
    content = camt.payment("60.00", reference=invoice.payment_reference)
    bank_file(zev, content)
    again = bank_file(zev, content)
    assert invoice.payments.count() == 1
    assert (again.bank_import.booked_count, again.bank_import.duplicate_count) == (0, 1)


@pytest.mark.parametrize("net_first", [False, True])
def test_a_changed_amount_for_the_same_transaction_cannot_pay_twice(zev, net_first):
    invoice = issued_invoice(payable_participant(zev), "199.00")
    payment = camt.detail(reference=invoice.payment_reference, number="T")
    net = camt.notification(camt.entry("99", payment, number="E1")).replace(
        b"<NtryDtls>", b'<Chrgs><TtlChrgsAndTaxAmt Ccy="CHF">1</TtlChrgsAndTaxAmt></Chrgs><NtryDtls>',
    )
    gross = camt.notification(camt.entry("110", payment, camt.detail("10", number="U"), number="E2"))
    first, second = (net, gross) if net_first else (gross, net)
    bank_file(zev, first)
    with pytest.raises(Camt054Error) as exc:
        bank_file(zev, second)
    assert exc.value.code == "camt_transaction_conflict"
    assert BankImport.objects.count() == 1
    assert invoice.payments.get().amount_chf == (99 if net_first else 100)


@pytest.mark.parametrize("change", [{"reference": "12345"}, {"currency": "EUR"}])
def test_contradictory_reports_do_not_replace_the_original(zev, invoice, change):
    bank_file(zev, camt.payment("100", number="T", reference=invoice.payment_reference))
    currency = change.get("currency", "CHF")
    with pytest.raises(Camt054Error) as exc:
        bank_file(zev, camt.notification(camt.entry("100", camt.detail(number="T", **change), currency=currency)))
    assert exc.value.code == "camt_transaction_conflict"
    assert invoice.payments.count() == 1


def test_a_mixed_batch_cannot_pay_more_than_the_account_received(zev, invoice):
    bank_file(zev, camt.notification(camt.entry(
        "20", camt.detail(reference=invoice.payment_reference), camt.detail("10", currency="EUR"),
    )))
    assert not invoice.payments.exists()
    assert transaction_of(zev).reason == Reason.BATCH_WITHOUT_DETAILS


def test_a_payment_reported_alone_and_in_the_batch_of_the_day_is_booked_once(zev, invoice):
    detail = camt.detail("60.00", reference=invoice.payment_reference, number="TX-1")
    bank_file(zev, camt.notification(camt.entry("60.00", detail, number="E-1"), message_id="A"))
    bank_file(zev, camt.notification(
        camt.entry("90.00", detail, camt.detail("30.00", number="TX-2"), number="E-2", batch=2), message_id="B",
    ))
    assert invoice.payments.count() == 1
    assert BankTransaction.objects.filter(zev=zev).count() == 2


def test_a_batch_of_already_known_details_still_blocks_its_total(zev, invoice):
    first = camt.detail("100.00", reference=invoice.payment_reference, number="TX-1")
    second = camt.detail("50.00", number="TX-2")
    bank_file(zev, camt.notification(
        camt.entry("100.00", first, number="E-1"), camt.entry("50.00", second, number="E-2"),
    ))
    for number in ("E-3", "E-4"):
        outcome = bank_file(zev, camt.notification(camt.entry("150.00", first, second, number=number, batch=2)))
        assert outcome.bank_import.duplicate_count == 2
    for number, total in (("E-1", "100.00"), ("E-3", "150.00"), ("E-4", "150.00")):
        outcome = bank_file(zev, camt.notification(camt.entry(total, number=number)))
        assert outcome.bank_import.duplicate_count == 1
    assert invoice.payments.count() == 1
    assert [row.remaining() for row in zev.bank_transactions.filter(status=Status.OPEN)] == [Decimal("50.00")]


def test_an_extra_digit_after_a_valid_rf_reference_prevents_automatic_booking(zev, invoice):
    assert invoice.payment_reference.startswith("RF")
    bank_file(zev, camt.payment("100.00", text=f"Invoice {invoice.payment_reference}7"))
    assert transaction_of(zev).reason == Reason.NO_REFERENCE
    assert not invoice.payments.exists()


def test_rf_embedded_in_a_longer_identifier_does_not_book(zev, invoice):
    bank_file(zev, camt.payment("100.00", text=f"X{invoice.payment_reference}END"))
    assert not invoice.payments.exists()


def test_a_fuller_message_completes_the_payment_it_repeats(zev, invoice):
    # First the credit advice without the reference, then the detailed notification.
    bank_file(zev, camt.payment("100.00", number="TX-1"))
    assert transaction_of(zev).reason == Reason.NO_REFERENCE

    outcome = bank_file(zev, camt.payment(
        "100.00", number="TX-1", reference=invoice.payment_reference, debtor="Anna Muster",
    ))
    row = transaction_of(zev)
    assert (row.status, row.reference, row.debtor_name) == (Status.BOOKED, invoice.payment_reference, "Anna Muster")
    assert invoice.payments.count() == 1
    assert (outcome.bank_import.booked_count, outcome.bank_import.duplicate_count) == (1, 0)


@pytest.mark.parametrize("detailed_first", [False, True])
def test_a_short_and_detailed_advice_in_the_same_file_use_the_same_reference(zev, invoice, detailed_first):
    entries = [
        camt.entry("100.00", camt.detail(number="TX-1")),
        camt.entry("100.00", camt.detail(number="TX-1", reference=invoice.payment_reference)),
    ]
    content = camt.notification(*(entries[::-1] if detailed_first else entries))
    outcome = bank_file(zev, content).bank_import
    assert (outcome.booked_count, outcome.duplicate_count) == (1, 1)
    assert transaction_of(zev).reference == invoice.payment_reference
    assert invoice.payments.count() == 1


def test_a_fuller_message_does_not_restore_expired_payer_data(zev, invoice, settings):
    settings.PRIVACY_BANK_PAYER_RETENTION_DAYS = 30
    bank_file(zev, camt.payment("100.00", number="TX-1"))
    BankTransaction.objects.update(created_at=timezone.now() - timedelta(days=31))
    bank_file(zev, camt.payment(
        "100.00", number="TX-1", debtor="Anna Muster", text="Privat", reference=invoice.payment_reference,
    ))
    row = transaction_of(zev)
    assert (row.status, row.debtor_name, row.remittance) == (Status.BOOKED, "", "")


def test_later_reports_do_not_restore_an_anonymised_payer(zev, invoice, owner):
    bank_file(zev, camt.payment("130.00", number="TX-1", debtor="Anna Muster"))
    assign_transaction(transaction_of(zev), invoice, user=owner)
    anonymize_locked(invoice.participant)
    for number in ("TX-1", "TX-2"):
        bank_file(zev, camt.payment(
            "130.00", number=number, reference=invoice.payment_reference, debtor="Anna Muster", text="Private",
        ))
    assert zev.bank_transactions.filter(reference=invoice.payment_reference, debtor_name="", remittance="").count() == 2


def test_a_fuller_message_does_not_reopen_what_a_manager_booked(zev, invoice, owner):
    bank_file(zev, camt.payment("100.00", number="TX-1"))
    assign_transaction(transaction_of(zev), invoice, user=owner)
    bank_file(zev, camt.payment("100.00", number="TX-1", reference=invoice.payment_reference))
    row = transaction_of(zev)
    assert (row.status, row.reference, invoice.payments.count()) == (Status.BOOKED, invoice.payment_reference, 1)


@pytest.mark.parametrize("closed", [False, True])
def test_the_payments_of_an_entry_replace_its_total(zev, invoice, owner, closed):
    details = camt.detail("100.00", reference=invoice.payment_reference, number="TX-1"), camt.detail("50.00", number="TX-2")
    bank_file(zev, _entry_of_the_day())
    assert transaction_of(zev).reason == Reason.BATCH_WITHOUT_DETAILS
    if closed:
        dismiss_transaction(transaction_of(zev), user=owner)

    result = bank_file(zev, _entry_of_the_day(*details)).bank_import
    assert (result.booked_count, result.review_count, result.duplicate_count) == (1, 1, 0)
    assert invoice.payments.get().amount_chf == Decimal("100.00")
    assert sorted(BankTransaction.objects.values_list("amount", "status")) == [
        (Decimal("50.00"), Status.OPEN), (Decimal("100.00"), Status.BOOKED),
    ]
    # The total comes once more: it is known.
    again = bank_file(zev, _entry_of_the_day())
    assert BankTransaction.objects.count() == 2
    assert again.bank_import.duplicate_count == 1


@pytest.mark.parametrize("number", ["TX-1", ""])
def test_a_closed_single_entry_can_still_be_itemised(zev, invoice, owner, number):
    def content(*details):
        return camt.notification(camt.entry("100.00", *details, number="E-1"))

    bank_file(zev, content())
    dismiss_transaction(transaction_of(zev), user=owner)
    detail = camt.detail("100.00", number=number, reference=invoice.payment_reference)
    outcome = bank_file(zev, content(detail)).bank_import
    assert (outcome.booked_count, outcome.duplicate_count) == (1, 0)
    assert invoice.payments.get().amount_chf == Decimal("100.00")
    assert not BankTransaction.objects.filter(status=Status.DISMISSED).exists()


@pytest.mark.parametrize("number", ["", "TX-1"])
def test_a_numbered_single_entry_is_stable_when_a_fuller_report_adds_the_payer(zev, invoice, owner, number):
    first = camt.entry("100.00", camt.detail(), number="E-1")
    bank_file(zev, camt.notification(first))
    other = issued_invoice(payable_participant(zev, first="Beat"))
    assign_transaction(transaction_of(zev), other, user=owner)
    full = camt.detail(number=number, reference=invoice.payment_reference, debtor="Anna")
    result = bank_file(zev, camt.notification(camt.entry("100.00", full, number="E-1"))).bank_import
    assert (result.booked_count, result.duplicate_count) == (0, 1)
    assert not invoice.payments.exists()
    assert other.payments.count() == 1


@pytest.mark.parametrize("separate_file", [False, True])
def test_spending_a_batch_blocks_the_same_payment_reported_alone(zev, invoice, owner, separate_file):
    bank_file(zev, _single_payment_without_a_transaction_number())
    other = issued_invoice(payable_participant(zev, first="Beat"), "150.00")
    assign_transaction(transaction_of(zev), other, user=owner)
    first = camt.detail(reference=invoice.payment_reference, number="TX-1")
    batch = camt.entry("150.00", first, camt.detail("50.00", number="TX-2"), number="E-1", batch=2)
    standalone = camt.entry("100.00", first, number="E-2")
    if separate_file:
        bank_file(zev, camt.notification(batch))
    content = camt.notification(standalone) if separate_file else camt.notification(standalone, batch)
    assert bank_file(zev, content).bank_import.booked_count == 0
    assert not invoice.payments.exists()
    assert other.payments.get().amount_chf == Decimal("150.00")
    delete_payment(other.payments.get())
    assert bank_file(zev, camt.notification(standalone)).bank_import.booked_count == 1


def test_a_known_detail_on_a_shared_account_is_blocked_by_its_used_total(zev, owner, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    other = issued_invoice(payable_participant(neighbour), "150.00")
    bank_file(zev, camt.payment("100.00", number="TX-1"))
    separate = transaction_of(zev)
    bank_file(neighbour, _single_payment_without_a_transaction_number())
    assign_transaction(transaction_of(neighbour), other, user=owner)
    bank_file(neighbour, _entry_of_the_day(camt.detail(number="TX-1"), camt.detail("50.00", number="TX-2")))
    assert separate.remaining() == 0
    with pytest.raises(BankTransactionError, match="no longer available"):
        assign_transaction(separate, invoice, user=owner)
    assert not invoice.payments.exists()


def test_a_dismissed_detail_stays_closed_when_an_unnumbered_detail_gains_a_reference(zev, invoice, owner):
    bank_file(zev, camt.notification(camt.entry("100.00", camt.detail(), number="E-1")))
    dismiss_transaction(transaction_of(zev), user=owner)
    full = camt.detail(reference=invoice.payment_reference)
    bank_file(zev, camt.notification(camt.entry("100.00", full, number="E-1")))
    assert transaction_of(zev).status == Status.DISMISSED
    assert not invoice.payments.exists()


def test_a_total_a_manager_has_used_is_not_replaced(zev, invoice, owner):
    bank_file(zev, _single_payment_without_a_transaction_number())
    assign_transaction(transaction_of(zev), invoice, user=owner)
    bank_file(zev, _entry_of_the_day(
        camt.detail("100.00", reference=invoice.payment_reference, number="TX-1"), camt.detail("50.00", number="TX-2"),
    ))
    assert transaction_of(zev).amount == Decimal("150.00")
    assert invoice.payments.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL transaction locks")
def test_concurrent_first_imports_of_a_total_and_its_details(zev, invoice, owner):
    details = _entry_of_the_day(camt.detail("100.00", reference=invoice.payment_reference), camt.detail("50.00"))
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            bank_file(zev, _entry_of_the_day(), user=owner)
            pending = blocked_call(pool, lambda: bank_file(zev, details, user=owner), "pg_advisory_xact_lock")
        assert pending.result(timeout=10).bank_import.booked_count == 1
    assert sorted(BankTransaction.objects.values_list("amount", flat=True)) == [Decimal("50"), Decimal("100")]
    assert invoice.payments.get().amount_chf == Decimal("100")


def test_a_total_spent_in_another_community_blocks_the_details(owner, zev, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    other = issued_invoice(payable_participant(neighbour), "150.00")
    bank_file(zev, _single_payment_without_a_transaction_number())
    bank_file(neighbour, _single_payment_without_a_transaction_number())
    assign_transaction(transaction_of(neighbour), other, user=owner)

    outcome = bank_file(zev, _entry_of_the_day(
        camt.detail("100.00", reference=invoice.payment_reference), camt.detail("50.00"),
    )).bank_import
    assert (outcome.booked_count, outcome.duplicate_count) == (0, 2)
    assert not invoice.payments.exists()
    assert transaction_of(zev).remaining() == Decimal("0.00")


def test_importing_details_blocks_a_stale_total_in_another_community(owner, zev, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    other = issued_invoice(payable_participant(neighbour), "150.00")
    bank_file(neighbour, _entry_of_the_day())
    total = transaction_of(neighbour)
    bank_file(zev, _entry_of_the_day(
        camt.detail("100.00", reference=invoice.payment_reference), camt.detail("50.00"),
    ))
    assert total.remaining() == Decimal("0.00")
    with pytest.raises(BankTransactionError) as caught:
        assign_transaction(total, other, user=owner)
    assert caught.value.code == "bank_transaction_not_assignable"
    assert not other.payments.exists()
    assert invoice.payments.count() == 1


def test_two_equal_payments_are_both_kept(zev, invoice):
    detail = camt.detail("100.00", reference=invoice.payment_reference)
    bank_file(zev, camt.notification(camt.entry("100.00", detail), camt.entry("100.00", detail)))
    assert list(BankTransaction.objects.order_by("status").values_list("status", "reason")) == [
        (Status.BOOKED, ""), (Status.OPEN, Reason.INVOICE_PAID),
    ]


def test_a_payment_a_manager_removed_is_not_booked_again(zev, invoice):
    content = camt.payment("100.00", reference=invoice.payment_reference)
    bank_file(zev, content)
    delete_payment(invoice.payments.get())
    row = transaction_of(zev)
    assert (row.status, row.reason, row.remaining()) == (Status.OPEN, Reason.PAYMENT_REMOVED, Decimal("100.00"))

    bank_file(zev, content)
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT
    assert not invoice.payments.exists()


@pytest.mark.parametrize("closed", [False, True])
def test_a_new_bank_number_preserves_a_manual_decision(zev, invoice, owner, closed):
    def advice(ref, number):
        detail = camt.detail(reference=ref, number=number, debtor="Payer", text="Private")
        return camt.notification(camt.entry("100", detail, number="E"))

    bank_file(zev, advice("" if closed else invoice.payment_reference, ""))
    row = transaction_of(zev)
    if closed:
        dismiss_transaction(row, note="Already refunded", user=owner)
    else:
        delete_payment(invoice.payments.get())
    bank_file(zev, advice(invoice.payment_reference, "T"))
    bank_file(zev, advice("", ""))
    updated = transaction_of(zev)
    assert updated.pk == row.pk and updated.created_at == row.created_at and updated.has_transaction_id
    assert not invoice.payments.exists()
    if closed:
        assert updated.note == "Already refunded" and updated.status == Status.DISMISSED
        assert not updated.debtor_name and not updated.remittance
    else:
        assert updated.reason == Reason.PAYMENT_REMOVED


@pytest.mark.parametrize("batch", [0, 2])
def test_an_entry_without_payments_cannot_spend_a_standalone_credit_again(zev, invoice, owner, batch):
    another = issued_invoice(payable_participant(zev, first="Second"), "150.00")
    detail = camt.detail("100.00", reference=invoice.payment_reference, number="TX-1")
    bank_file(zev, camt.notification(camt.entry("100.00", detail)))
    bank_file(zev, camt.notification(camt.entry("150.00", number="E-1", batch=batch)))
    total = transaction_of(zev, amount="150.00")
    assert total.reason == Reason.BATCH_WITHOUT_DETAILS
    with pytest.raises(BankTransactionError, match="cannot be assigned"):
        assign_transaction(total, another, user=owner)
    outcome = bank_file(zev, _entry_of_the_day(detail, camt.detail("50.00", number="TX-2"))).bank_import
    assert (outcome.duplicate_count, outcome.review_count) == (1, 1)
    assert invoice.payments.get().amount_chf == Decimal("100.00")
    assert not another.payments.exists()
    assert not BankSnapshot.from_zev(zev).conflicts(zev.pk, lock=True)


def test_a_late_conflict_does_not_make_the_community_unrestorable(zev, invoice, owner):
    another = issued_invoice(payable_participant(zev, first="Second"), "150.00")
    detail = camt.detail("100.00", reference=invoice.payment_reference, number="TX-1")
    bank_file(zev, camt.notification(camt.entry("100.00", detail)))
    bank_file(zev, _single_payment_without_a_transaction_number())
    assign_transaction(transaction_of(zev, amount="150.00"), another, user=owner)
    with pytest.raises(Camt054Error) as error:
        bank_file(zev, _entry_of_the_day(detail, camt.detail("50.00", number="TX-2")))
    assert error.value.code == "camt_booking_conflict"
    assert not BankSnapshot.from_zev(zev).conflicts(zev.pk, lock=True)
    delete_payment(another.payments.get())
    bank_file(zev, _entry_of_the_day(detail, camt.detail("50.00", number="TX-2")))
    assert Payment.objects.get().invoice == invoice


@pytest.mark.parametrize("copy", [True, False])
@pytest.mark.parametrize("number", ["", "NOTPROVIDED"])
def test_changed_payer_on_unnumbered_advice_needs_review(zev, invoice, copy, number):
    for payer in ("Anna Muster", "Muster Anna"):
        content = camt.payment("50.00", reference=invoice.payment_reference, debtor=payer, number=number)
        if copy and payer.startswith("Muster"):
            content = content.replace(b"<Acct>", b"<CpyDplctInd>DUPL</CpyDplctInd><Acct>")
        bank_file(zev, content)
    assert invoice.payments.count() == 1
    assert transaction_of(zev, status=Status.OPEN).reason == Reason.POSSIBLE_DUPLICATE


def test_an_unnumbered_duplicate_notice_is_not_automatically_booked(zev, invoice):
    content = camt.payment("50.00", reference=invoice.payment_reference)
    bank_file(zev, content.replace(b"<Acct>", b"<CpyDplctInd>DUPL</CpyDplctInd><Acct>"))
    assert not invoice.payments.exists()
    assert transaction_of(zev).reason == Reason.POSSIBLE_DUPLICATE
