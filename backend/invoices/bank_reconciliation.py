"""Reconcile camt.054 payments (SPEC-2026-12-bank-reconciliation-camt054).

Lock account identities during storage. For bookings, lock all copies of the
bank transaction in primary-key order before locking the invoice.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from notifications import producers as notification_producers
from zev.locks import lock_bank_accounts, lock_participant_links, lock_zev_key_share

from .bank_import import store_bank_file
from .camt054 import is_valid_reference
from .models import BankImport, BankPaymentReference, BankTransaction, Invoice, InvoiceStatus, Payment
from .workflow import InvoiceWorkflowError, amount_due, delete_payment, record_payment

Reason = BankTransaction.Reason
Status = BankTransaction.Status

# A later file or a status change can settle these without a person. A payment a manager
# removed is not among them: booking it again would undo their decision.
_RETRY_REASONS = (
    "", Reason.UNKNOWN_REFERENCE, Reason.INVOICE_NOT_SENT, Reason.FUTURE_DATED, Reason.USED_ELSEWHERE,
    Reason.REVERSAL_UNMATCHED, Reason.REVERSAL_MANUAL, Reason.REVERSAL_BLOCKED,
)


class BankTransactionError(Exception):
    """A manual decision on a bank transaction is not possible."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass
class Booking:
    transaction: BankTransaction
    invoice: Invoice
    payment: Payment
    before_status: str
    # A reversal took the payment off its invoice again.
    taken_back: bool = False


@dataclass
class ImportOutcome:
    bank_import: BankImport
    # Payments for other ZEVs the importer manages, by ZEV. Import the file there too.
    other_zevs: list[dict] = field(default_factory=list)


def import_bank_file(
    *, zev, file_name: str, content: bytes, user, record: Callable[[Booking], None] = lambda booking: None,
    accepted: Callable[[BankImport], None] = lambda bank_import: None,
) -> ImportOutcome:
    """Import a notification and call ``record`` inside each booking transaction."""
    bank_import, new, known, other_zevs = store_bank_file(zev, file_name, content, user, accepted)
    _retry_open_transactions(bank_import, new, known, user, record)
    return ImportOutcome(bank_import=bank_import, other_zevs=other_zevs)


def _waiting_transactions(zev):
    rows = BankTransaction.objects.filter(zev=zev).order_by("booked_on", "is_reversal", "created_at", "id")
    waiting = rows.filter(status=Status.OPEN).exclude(
        reason=Reason.FUTURE_DATED, booked_on__gt=timezone.localdate(),
    )
    # Do not lock an entire backlog of unknown references on every file.
    references = Invoice.objects.filter(zev=zev).exclude(payment_reference="").order_by()
    waiting = waiting.exclude(
        Q(reason=Reason.UNKNOWN_REFERENCE) & ~Q(reference__in=references.values("payment_reference")),
    )
    # Include replacements from an interrupted import in the date-ordered pass.
    returned = rows.filter(is_reversal=True, status=Status.BOOKED).exclude(reference="").values("reference")
    reopened = Invoice.objects.filter(zev=zev, status=InvoiceStatus.SENT, payment_reference__in=returned)
    eligible = waiting.filter(reason__in=_RETRY_REASONS) | waiting.filter(
        reason=Reason.INVOICE_PAID, reference__in=reopened.values("payment_reference"),
    )
    for pk, account, reversal, ref, day in eligible.values_list("pk", "account", "is_reversal", "reference", "booked_on"):
        yield pk, account, reversal
        # Reconsider an earlier replacement before advancing to the next day.
        if reversal and ref and rows.filter(pk=pk, status=Status.BOOKED).exists():
            yield from waiting.filter(
                reason=Reason.INVOICE_PAID, reference=ref, booked_on__lte=day,
            ).values_list("pk", "account", "is_reversal")


def _retry_open_transactions(
    bank_import: BankImport, review: set[str], known: set[str], user, record: Callable[[Booking], None],
) -> None:
    """Process in booking order, credits first on the same day. Commit each decision with its audit."""
    zev = bank_import.zev
    for pk, account, is_reversal in _waiting_transactions(zev):
        with transaction.atomic():
            lock_zev_key_share(zev.pk)
            if is_reversal:
                # A reversal locks the debit before its credit. Serialize with
                # storage and restore, which lock both in primary-key order.
                lock_bank_accounts({account})
            row = _lock(pk)
            if row is None or row.status != Status.OPEN or row.reason not in (*_RETRY_REASONS, Reason.INVOICE_PAID):
                continue
            if row.booked_on > timezone.localdate():
                _leave_open(row, Reason.FUTURE_DATED)
                continue
            if row.is_reversal:
                for booking in _apply_reversal(row, user):
                    record(booking)
                if row.status != Status.BOOKED:
                    continue
                bank_import.reversed_count += 1
                review.discard(row.reverses.dedupe_key)
            else:
                booking = _match_credit(row, user)
                if not booking:
                    continue
                record(booking)
                bank_import.booked_count += 1
            if row.dedupe_key in known:
                bank_import.duplicate_count -= 1
            if row.status == Status.OPEN:
                review.add(row.dedupe_key)
            else:
                review.discard(row.dedupe_key)
            bank_import.review_count = len(review)
            bank_import.save(update_fields=["booked_count", "reversed_count", "review_count", "duplicate_count"])

    _notify_settled(zev)


@transaction.atomic
def _notify_settled(zev):
    # A reversal deletes the payment and its pending notice together.
    pending = Payment.objects.filter(invoice__zev=zev, paid_notice_pending=True)
    payments = dict(pending.select_for_update(of=("self",)).order_by("pk").values_list("pk", "invoice_id"))
    settled = Invoice.objects.filter(pk__in=payments.values(), status=InvoiceStatus.PAID)
    for invoice in settled.select_related("zev", "participant__party"):
        notification_producers.notify_invoice_paid(invoice)
    pending.filter(pk__in=payments).update(paid_notice_pending=False)


def _match_credit(row: BankTransaction, user) -> Booking | None:
    if row.is_entry_total:
        _leave_open(row, Reason.BATCH_WITHOUT_DETAILS)
        return None
    if not row.reference:
        _leave_open(row, Reason.NO_REFERENCE)
        return None
    invoice = Invoice.objects.select_related("zev", "participant__party").select_for_update(of=("self",)).filter(
        zev_id=row.zev_id, payment_reference=row.reference,
    ).first()
    if invoice is None or (
        invoice.payment_iban != row.account and not BankPaymentReference.objects.filter(
            zev_id=row.zev_id, dedupe_key=row.dedupe_key, reference=row.reference,
        ).exists()
    ):
        _leave_open(row, Reason.UNKNOWN_REFERENCE)
        return None
    available = row.remaining()
    if available <= 0:
        _leave_open(row, Reason.USED_ELSEWHERE)
        return None
    if invoice.status == InvoiceStatus.SENT and invoice.payments.filter(
        bank_transaction__isnull=True, amount_chf=row.amount,
    ).exists():
        _leave_open(row, Reason.POSSIBLE_DUPLICATE)
        return None
    try:
        return _book(row, invoice, available, user, automatic=True)
    except InvoiceWorkflowError:
        _leave_open(row, _refusal_reason(invoice))
        return None


def _lock(pk) -> BankTransaction | None:
    """Lock a payment, and the same payment in every other ZEV that imported it."""
    same_payment = BankTransaction.objects.filter(pk=pk).values("dedupe_key")
    rows = BankTransaction.objects.select_for_update().filter(dedupe_key__in=same_payment).order_by("pk")
    return next((row for row in rows if row.pk == pk), None)


def _leave_open(row: BankTransaction, reason: str) -> None:
    if row.status == Status.OPEN and row.reason == reason:
        return
    row.status = Status.OPEN
    row.reason = reason
    row.save(update_fields=["status", "reason"])


def _refusal_reason(invoice: Invoice) -> str:
    """Why the invoice takes no payment, from its current state."""
    current = Invoice.objects.get(pk=invoice.pk)
    if current.status == InvoiceStatus.PAID:
        return Reason.INVOICE_PAID
    if current.status == InvoiceStatus.CANCELLED:
        return Reason.INVOICE_CANCELLED
    if current.status != InvoiceStatus.SENT:
        return Reason.INVOICE_NOT_SENT
    if amount_due(current) <= 0:
        return Reason.NOTHING_TO_COLLECT
    return Reason.NOT_BOOKABLE


def _book(
    row: BankTransaction, invoice: Invoice, available: Decimal, user, *,
    amount: Decimal | None = None, automatic: bool = False,
) -> Booking:
    before = record_payment(
        invoice, amount_chf=available if amount is None else amount, paid_on=row.booked_on, user=user,
        bank_transaction=row, cap_at_outstanding=amount is None, notify_paid=not automatic,
    )
    if not automatic and Invoice.objects.filter(pk=invoice.pk, participant__anonymized_at__isnull=False).exists():
        row.debtor_name = row.remittance = ""
        row.save(update_fields=["debtor_name", "remittance"])
    rest = available - before["payment"].amount_chf
    rest_reason = Reason.OVERPAID if automatic else Reason.PARTLY_ASSIGNED
    row.status = Status.OPEN if rest > 0 else Status.BOOKED
    row.reason = rest_reason if rest > 0 else ""
    row.save(update_fields=["status", "reason"])
    return Booking(transaction=row, invoice=invoice, payment=before["payment"], before_status=before["status"])


def _apply_reversal(row: BankTransaction, user) -> list[Booking]:
    """Prefer an unused duplicate so a double payment keeps the booked credit."""
    if not is_valid_reference(row.reference):
        _leave_open(row, Reason.REVERSAL_UNMATCHED)
        return []
    credits = list(BankTransaction.objects.select_for_update().filter(
        zev_id=row.zev_id, account=row.account, is_reversal=False, reference=row.reference,
        amount=row.amount, currency=row.currency, booked_on__lte=row.booked_on,
        status__in=(Status.OPEN, Status.BOOKED, Status.DISMISSED),
    ).exclude(reference="").order_by("-booked_on", "-created_at", "id"))
    if not credits:
        _leave_open(row, Reason.REVERSAL_UNMATCHED)
        return []
    # A closed duplicate may already have been refunded outside openZEV.
    if any(credit.reason == Reason.POSSIBLE_DUPLICATE for credit in credits) or (
        len(credits) > 1 and any(credit.status == Status.DISMISSED for credit in credits)
    ):
        _leave_open(row, Reason.REVERSAL_BLOCKED)
        return []
    allocations = {credit.pk: Counter() for credit in credits}
    for credit_id, invoice_id, amount in Payment.objects.filter(bank_transaction__in=credits).values_list(
        "bank_transaction_id", "invoice_id", "amount_chf",
    ):
        allocations[credit_id][invoice_id] += amount
    # Unused duplicates are interchangeable. Used credits are only interchangeable
    # if removing either would have the same effect on every invoice.
    credit = min(credits, key=lambda candidate: bool(allocations[candidate.pk]))
    applied = allocations[credit.pk]
    if applied and any(other != applied for other in allocations.values()):
        _leave_open(row, Reason.REVERSAL_BLOCKED)
        return []
    copies = BankTransaction.with_usage().filter(dedupe_key=credit.dedupe_key)
    if copies.filter(Q(covered=True) | Q(reserved__gt=0)).exists() or Payment.objects.filter(
        bank_transaction__in=copies.exclude(pk=credit.pk),
    ).exists():
        _leave_open(row, Reason.REVERSAL_BLOCKED)
        return []
    if not applied and Payment.objects.filter(
        invoice__zev_id=row.zev_id, invoice__payment_reference=row.reference, bank_transaction__isnull=True,
    ).exists():
        _leave_open(row, Reason.REVERSAL_MANUAL)
        return []

    removed = []
    try:
        with transaction.atomic():
            for payment in Payment.objects.filter(bank_transaction=credit).select_related(
                "invoice__zev", "invoice__participant__party",
            ):
                before = delete_payment(payment)
                removed.append(Booking(
                    transaction=row, invoice=payment.invoice, payment=payment, before_status=before["status"],
                    taken_back=True,
                ))
    except InvoiceWorkflowError:
        _leave_open(row, Reason.REVERSAL_BLOCKED)
        return []
    now = timezone.now()
    BankTransaction.objects.filter(pk=credit.pk).update(status=Status.REVERSED, reason="", resolved_at=now)
    row.status, row.reason, row.reverses = Status.BOOKED, "", credit
    row.resolved_by, row.resolved_at = user, now
    row.save(update_fields=["status", "reason", "reverses", "resolved_by", "resolved_at"])
    return removed


# ── Decisions by a manager ─────────────────────────────────────────────────


def _lock_open(row: BankTransaction) -> BankTransaction:
    locked = _lock(row.pk)
    # A fuller message about the same payment can have replaced the row.
    if locked is None or locked.status != Status.OPEN:
        raise BankTransactionError("bank_transaction_closed", "This bank payment has already been dealt with.")
    return locked


def assign_transaction(
    row: BankTransaction, invoice: Invoice, *, amount: Decimal | None = None,
    expected_remaining: Decimal | None = None, user,
) -> Booking:
    """Book an open credit, or part of it, on an invoice a manager chose."""
    with transaction.atomic():
        lock_zev_key_share(row.zev_id)
        lock_participant_links(row.zev_id, shared=True)
        locked = _lock_open(row)
        if locked.is_entry_total or locked.is_reversal or locked.currency != "CHF" or invoice.zev_id != locked.zev_id:
            raise BankTransactionError(
                "bank_transaction_not_assignable", "This bank payment cannot be assigned to the invoice.",
            )
        rest = locked.remaining()
        if rest <= 0:
            raise BankTransactionError(
                "bank_transaction_used_elsewhere", "This payment is no longer available on the shared account.",
            )
        _check_balance(expected_remaining, rest)
        if amount is not None and amount > rest:
            raise BankTransactionError(
                "bank_transaction_amount_exceeded", "The amount is more than what is left of the bank payment.",
            )
        try:
            booking = _book(locked, invoice, rest, user, amount=amount)
        except InvoiceWorkflowError as exc:
            raise BankTransactionError("invoice_takes_no_payment", exc.user_message) from exc
        BankTransaction.objects.filter(pk=locked.pk).update(resolved_by=user, resolved_at=timezone.now())
    return booking


def _check_balance(expected: Decimal | None, actual: Decimal) -> None:
    if expected is not None and expected != actual:
        raise BankTransactionError(
            "bank_transaction_changed", "The remaining amount has changed. Check the bookings before trying again.",
        )


def dismiss_transaction(
    row: BankTransaction, *, note: str = "", expected_remaining: Decimal | None = None, user,
) -> BankTransaction:
    """Close an open transaction without booking it, and forget who paid and what for."""
    with transaction.atomic():
        locked = _lock_open(row)
        _check_balance(expected_remaining, locked.remaining())
        locked.status, locked.reason = Status.DISMISSED, ""
        locked.debtor_name = locked.remittance = ""
        locked.note = note.strip()
        locked.resolved_by, locked.resolved_at = user, timezone.now()
        locked.save(update_fields=[
            "status", "reason", "debtor_name", "remittance", "note", "resolved_by", "resolved_at",
        ])
    return locked
