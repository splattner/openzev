"""Invoice transitions shared by HTTP views and the Celery email task.

    draft ──approve──▶ approved ──mark_sent──▶ sent ──mark_paid──▶ paid
      │                   │                      │  ◀─delete_payment─┘
      └───────cancel──────┴──────────cancel──────┘

Cancellation is terminal. The engine can replace drafts and cancelled invoices
only if they were never approved (``approved_at``, ADR 0037).

Payments and credits (#388)
---------------------------
A sent invoice becomes paid when payments cover the balance. Removing a
mistaken payment can reopen it. An invoice with recorded payments cannot
be cancelled or deleted directly. A full correction cancels it and credits
the money received. A partial credit leaves its status unchanged.

The engine applies open credits after VAT. Cancellation and full reversal
release those credits for reuse. A refund pays out the remaining credit.

Concurrency (#572)
------------------
Transitions re-read the invoice inside the transaction because the caller's
instance may be stale. PostgreSQL serializes competing transitions with
SELECT FOR UPDATE. SQLite ignores that clause, so only PostgreSQL exercises
the row-lock guarantee. Email delivery takes the lock after SMTP completes.
"""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Exists, F, OuterRef, Sum
from django.utils import timezone

from inbox import producers as inbox_producers
from notifications import producers as notification_producers
from tariffs.dynamic import protocol
from tariffs.dynamic.adapters import DynamicApiVersion
from zev import access
from zev.locks import lock_participant_links, lock_zev_key_share
from zev.models import VatMode

from .job_recovery import pending_pdf
from .models import (
    BankTransaction, Credit, CreditApplication, CreditKind, Invoice, InvoiceDynamicSourceEvidence,
    InvoicePdfStatus, InvoiceStatus, Payment,
)
from .rounding import rounding_difference, rounding_step

_CENT = Decimal("0.01")
_ZERO = Decimal("0")


class InvoiceWorkflowError(Exception):
    """Raised when an invoice status transition is not allowed.

    ``user_message`` carries a safe, predefined string describing the guard
    violation. Views should use this attribute in HTTP responses rather than
    ``str(self)`` to avoid broad exception-message exposure flagged by static
    analysis tools.
    """

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.user_message: str = message
        self.code = code


class InvoiceApprovalError(InvoiceWorkflowError):
    """A coded refusal reported for both single and batch approvals."""

    def __init__(self, message: str, code: str, **params):
        super().__init__(message)
        self.details = {"code": code, **params}


class InvoicePaymentError(InvoiceApprovalError):
    """Payment data that must be corrected before issuing an invoice."""

    def __init__(self, message: str, code: str = "invalid_payment_data", **params):
        super().__init__(message, code, **params)


class InvoiceConflict(InvoiceWorkflowError):
    """The notes or balance reviewed by the manager changed."""


def market_evidence():
    """Use the draft's frozen sources even if its tariff has since changed."""
    return Exists(InvoiceDynamicSourceEvidence.objects.filter(
        invoice_id=OuterRef("pk"), source__api_version=DynamicApiVersion.BFE_MARKET_PRICE,
    ))


def market_approval_blocked(invoice: Invoice) -> bool:
    if protocol.BFE_MARKET_BILLING_RELEASED:
        return False
    if hasattr(invoice, "has_market_evidence"):
        return invoice.has_market_evidence
    return invoice.dynamic_evidence.filter(source__api_version=DynamicApiVersion.BFE_MARKET_PRICE).exists()


def _lock_and_transition(
    invoice, *, allowed_from, to_status, invalid_message, extra_fields=None, guard=None, on_transition=None,
    demand_cache=None,
):
    """Validate and apply a status transition against the row's committed
    state, then mirror the result onto the caller's ``invoice`` instance.

    ``allowed_from`` is a single status or a set of them; the transition is
    refused unless the row's *current* status (re-read under a row lock, not
    whatever ``invoice.status`` held when it was loaded) is one of them.
    ``invalid_message`` is called with that current status to build the
    ``InvoiceWorkflowError`` message when the guard fails. ``guard``, if given,
    is called with the locked row and returns a refusal message or ``None``.
    A callable ``extra_fields`` builds its values from the locked row.
    ``on_transition``, if given, is called with the locked row inside the same
    transaction, after the status is saved.

    On success, the written fields are copied back onto ``invoice`` so the
    caller keeps its own instance — with its prefetched relations — for
    serialization/audit use, while it now reports the persisted state. On
    failure, ``invoice.status`` is corrected to that same reality before
    raising, so a caller can't go on to describe a transition that never
    happened using a stale value.
    """
    with transaction.atomic():
        rows = Invoice.objects.select_for_update(of=("self",))
        if to_status == InvoiceStatus.APPROVED:
            from .demand import lock_demand_inputs, with_demand_check

            if demand_cache is None:
                lock_demand_inputs(invoice.zev_id)
            rows = with_demand_check(rows.select_related("zev", "participant__party")).annotate(
                has_market_evidence=market_evidence(),
            )
        locked = rows.get(pk=invoice.pk)
        allowed = {allowed_from} if isinstance(allowed_from, str) else set(allowed_from)
        if locked.status not in allowed:
            invoice.status = locked.status
            raise InvoiceWorkflowError(invalid_message(locked.status))
        refusal = guard(locked) if guard else None
        if refusal:
            invoice.status = locked.status
            raise InvoiceWorkflowError(refusal)

        if callable(extra_fields):
            extra_fields = extra_fields(locked)
        before_status = locked.status
        locked.status = to_status
        locked.updated_at = timezone.now()
        update_fields = ["status", "updated_at"]
        if extra_fields:
            for field, value in extra_fields.items():
                setattr(locked, field, value)
                update_fields.append(field)
        locked.save(update_fields=update_fields)
        if on_transition:
            on_transition(locked)

    invoice.status = locked.status
    invoice.updated_at = locked.updated_at
    if extra_fields:
        for field in extra_fields:
            setattr(invoice, field, getattr(locked, field))
    return {"status": before_status}


def approve_invoice(invoice: Invoice, *, demand_cache=None) -> dict:
    """Transition draft → approved. Returns the ``before`` diff dict.

    Freeze a fresh party copy, set the invoice and due dates and clear the PDF reference
    in one transaction.
    """
    from .demand import DemandError, validate_draft
    from .document_parties import build_copy
    from .pdf import delete_stored_pdf, validate_issued_payment

    def approval_fields(locked):
        if market_approval_blocked(locked):
            raise InvoiceApprovalError(protocol.BFE_BILLING_MESSAGE, protocol.BFE_BILLING_CODE)
        if locked.needs_demand_check:
            try:
                validate_draft(locked, demand_cache)
            except DemandError as exc:
                raise InvoiceApprovalError(
                    "Review the monthly demand allocation before approval.", exc.code, **exc.details(),
                ) from exc
        fields = build_copy(locked)
        validate_issued_payment(locked, **fields)
        if locked.pdf_file:
            storage = locked.pdf_file.storage
            stored_name = locked.pdf_file.name
            transaction.on_commit(lambda: delete_stored_pdf(storage, stored_name))
        approved_at = timezone.now()
        invoice_date = timezone.localdate(approved_at)
        return {
            **fields, "pdf_file": "", "pdf_status": InvoicePdfStatus.NONE,
            # Never cleared: from here on the invoice is issued (ADR 0037).
            "approved_at": approved_at,
            "invoice_date": invoice_date,
            "due_date": invoice_date + timedelta(days=locked.zev.payment_term_days),
        }

    return _lock_and_transition(
        invoice,
        allowed_from=InvoiceStatus.DRAFT,
        to_status=InvoiceStatus.APPROVED,
        invalid_message=lambda _current: "Only draft invoices can be approved.",
        extra_fields=approval_fields,
        demand_cache=demand_cache,
    )


def mark_invoice_sent(invoice: Invoice) -> dict:
    """Transition approved → sent and stamp ``sent_at``. Returns the ``before`` diff dict."""
    before = _lock_and_transition(
        invoice,
        allowed_from=InvoiceStatus.APPROVED,
        to_status=InvoiceStatus.SENT,
        invalid_message=lambda _current: "Only approved invoices can be marked as sent.",
        extra_fields={"sent_at": timezone.now()},
    )
    # The invoice is the deliverable: a failure to reach the inbox never undoes the transition.
    document = inbox_producers.deliver_sent_invoice(invoice, delivered_at=invoice.sent_at, render_missing=True)
    notification_producers.notify_invoice_sent(invoice, document)
    return before


def paid_chf(invoice_pk) -> Decimal:
    """Sum of the payments recorded for an invoice."""
    total = Payment.objects.filter(invoice_id=invoice_pk).aggregate(
        total=Sum("amount_chf")
    )["total"]
    return (total or _ZERO).quantize(_CENT)


def amount_due(invoice: Invoice) -> Decimal:
    """What the invoice asks the participant to pay: the total less the credit
    applied, never below zero. Negative for a producer payout."""
    return invoice.amount_due_chf


def credit_remaining(credit_pk) -> Decimal:
    """What is left of a credit: amount less its active applications and what
    was refunded. Queried, not read from a prefetch, so callers can decide on
    it after taking the row lock."""
    credit = Credit.objects.get(pk=credit_pk)
    applied = CreditApplication.objects.filter(credit_id=credit_pk, released_at__isnull=True).aggregate(
        total=Sum("amount_chf")
    )["total"] or Decimal("0")
    return credit.amount_chf - applied - credit.refunded_chf


def apply_open_credits(invoice: Invoice) -> Decimal:
    """Set the participant's open credit notes against a new invoice, oldest
    first, until its total is covered or the credits run out. Returns the
    amount applied (also stored on ``invoice.credit_applied_chf``).

    Called by the engine inside its transaction, after the invoice exists. The
    line items, subtotal, VAT and total are not touched. Nothing is applied to
    an invoice with nothing to collect (total <= 0).

    The credit rows are locked first and the balances worked out afterwards in
    separate queries: ``FOR UPDATE`` cannot be combined with an aggregate on
    PostgreSQL. Two concurrent generations for one participant serialize on
    these locks, so a credit is never used twice.
    """
    if invoice.total_chf <= 0:
        return Decimal("0")
    credit_ids = list(
        Credit.objects.select_for_update(of=("self",))
        .filter(zev_id=invoice.zev_id, participant_id=invoice.participant_id)
        .order_by("created_at", "id")
        .values_list("pk", flat=True)
    )
    to_cover = invoice.total_chf
    applied = Decimal("0")
    for credit_id in credit_ids:
        if to_cover <= 0:
            break
        remaining = credit_remaining(credit_id)
        if remaining <= 0:
            continue
        amount = min(remaining, to_cover)
        CreditApplication.objects.create(credit_id=credit_id, invoice=invoice, amount_chf=amount)
        applied += amount
        to_cover -= amount
    if applied:
        invoice.credit_applied_chf = applied
        # The amount left to pay is rounded like the total (``Zev.invoice_rounding``):
        # a credit of CHF 12.33 against 87.45 leaves 75.12, asked for as 75.10.
        remainder = invoice.total_chf - applied
        invoice.due_rounding_chf = rounding_difference(remainder, rounding_step(invoice.zev)) if remainder > 0 else Decimal("0")
        invoice.save(update_fields=["credit_applied_chf", "due_rounding_chf"])
    return applied


def release_credit_applications(invoice_pk) -> Decimal:
    """Free the credit an invoice used (it was cancelled). Returns the amount.
    ``credit_applied_chf`` stays as issued."""
    active = CreditApplication.objects.filter(invoice_id=invoice_pk, released_at__isnull=True)
    released = active.aggregate(total=Sum("amount_chf"))["total"] or Decimal("0")
    active.update(released_at=timezone.now())
    return released


def _mirror_status(invoice: Invoice, locked: Invoice) -> None:
    invoice.status = locked.status
    invoice.updated_at = locked.updated_at


def record_payment(
    invoice: Invoice, *, amount_chf: Decimal, paid_on, note: str = "", user=None, bank_transaction=None,
    cap_at_outstanding: bool = False, notify_paid: bool = True,
    expected_outstanding_chf: Decimal | None = None, expected_updated_at: datetime | None = None,
) -> dict:
    """Book a payment against a sent invoice. Returns the ``before`` diff dict
    with the new ``payment`` under its own key.

    A positive amount due takes partial payments up to the outstanding amount;
    a payout (amount due ≤ 0) is only settled in full, through
    :func:`mark_invoice_paid`. The invoice turns ``paid`` once the payments
    cover the amount due.

    Automatic bank bookings may cap the amount at the locked balance.
    An explicit amount must still fit when the lock is acquired.
    """
    with transaction.atomic():
        if expected_updated_at is not None:
            lock_zev_key_share(invoice.zev_id)
        locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
        due = amount_due(locked)
        outstanding = due - paid_chf(locked.pk)
        # Removing another payment can restore the reviewed balance after a lost response.
        if ((expected_outstanding_chf is not None and outstanding != expected_outstanding_chf)
                or (expected_updated_at is not None and locked.updated_at != expected_updated_at)):
            raise InvoiceConflict("The invoice changed. Check the payments.", code="invoice_balance_changed")
        if locked.status != InvoiceStatus.SENT:
            _mirror_status(invoice, locked)
            raise InvoiceWorkflowError(
                "Invoice is already fully paid." if locked.status == InvoiceStatus.PAID
                else "Only sent invoices can receive payments."
            )
        if due <= 0:
            raise InvoiceWorkflowError(
                "The credit applied covers this invoice. Mark it as paid instead."
                if locked.total_chf > 0 else "This invoice has nothing to collect. Mark it as paid instead."
            )
        if cap_at_outstanding:
            amount_chf = min(amount_chf, outstanding)
        if amount_chf <= 0:
            raise InvoiceWorkflowError("The payment amount must be positive.")
        if paid_on > timezone.localdate():
            raise InvoiceWorkflowError("The payment date cannot be in the future.")
        if amount_chf > outstanding:
            raise InvoiceWorkflowError(f"The payment exceeds the outstanding amount of CHF {outstanding:.2f}.")

        payment = Payment.objects.create(
            invoice=locked, amount_chf=amount_chf, paid_on=paid_on, note=note,
            source=Payment.Source.MANUAL if bank_transaction is None else Payment.Source.BANK_FILE,
            bank_transaction=bank_transaction, created_by=user,
            paid_notice_pending=not notify_paid and amount_chf == outstanding,
        )
        before_status = locked.status
        if amount_chf == outstanding:
            locked.status = InvoiceStatus.PAID
        locked.updated_at = timezone.now()
        locked.save(update_fields=["status", "updated_at"])

    _mirror_status(invoice, locked)
    if notify_paid and locked.status == InvoiceStatus.PAID:
        notification_producers.notify_invoice_paid(invoice)
    return {"status": before_status, "payment": payment}


def mark_invoice_paid(invoice: Invoice, *, paid_on=None, user=None) -> dict:
    """Transition sent → paid, booking the outstanding amount as one payment.

    Returns the ``before`` diff dict with the payment (``None`` when nothing
    was outstanding, e.g. a zero total) under ``payment``.
    """
    paid_on = paid_on or timezone.localdate()
    with transaction.atomic():
        locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if locked.status != InvoiceStatus.SENT:
            _mirror_status(invoice, locked)
            raise InvoiceWorkflowError("Only sent invoices can be marked as paid.")
        if paid_on > timezone.localdate():
            raise InvoiceWorkflowError("The payment date cannot be in the future.")
        outstanding = amount_due(locked) - paid_chf(locked.pk)
        payment = None
        if outstanding != 0:
            payment = Payment.objects.create(
                invoice=locked, amount_chf=outstanding, paid_on=paid_on,
                source=Payment.Source.MARK_PAID, created_by=user,
            )
        before_status = locked.status
        locked.status = InvoiceStatus.PAID
        locked.updated_at = timezone.now()
        locked.save(update_fields=["status", "updated_at"])

    _mirror_status(invoice, locked)
    notification_producers.notify_invoice_paid(invoice)
    return {"status": before_status, "payment": payment}


def delete_payment(payment: Payment) -> dict:
    """Remove a payment entered by mistake. Returns the ``before`` diff dict.

    A paid invoice whose payments no longer cover the amount due goes back to
    ``sent`` — the only way out of ``paid`` besides a correction. Money that came
    from a bank file returns to the open bank payments.
    """
    with transaction.atomic():
        # Bank transaction before invoice, like every booking from a bank file.
        bank_transaction = BankTransaction.objects.select_for_update().only("pk").filter(
            pk=payment.bank_transaction_id,
        ).exclude(status=BankTransaction.Status.REVERSED).first()
        locked = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
        if locked.status not in (InvoiceStatus.SENT, InvoiceStatus.PAID):
            raise InvoiceWorkflowError("Payments of a cancelled invoice cannot be removed.")
        if Credit.objects.filter(source_invoice_id=locked.pk).exists():
            raise InvoiceWorkflowError("Payments of an invoice with credit notes cannot be removed.")
        before_status = locked.status
        deleted, _ = Payment.objects.filter(pk=payment.pk).delete()
        if not deleted:
            raise InvoiceWorkflowError("This payment has already been removed.")
        if bank_transaction is not None:
            bank_transaction.status = BankTransaction.Status.OPEN
            bank_transaction.reason = BankTransaction.Reason.PAYMENT_REMOVED
            # A rest somebody closed is part of the payment to decide on again.
            bank_transaction.resolved_by, bank_transaction.resolved_at, bank_transaction.note = None, None, ""
            bank_transaction.save(update_fields=["status", "reason", "resolved_by", "resolved_at", "note"])
        if locked.status == InvoiceStatus.PAID and paid_chf(locked.pk) != amount_due(locked):
            locked.status = InvoiceStatus.SENT
        locked.updated_at = timezone.now()
        locked.save(update_fields=["status", "updated_at"])

    payment.invoice.status = locked.status
    payment.invoice.updated_at = locked.updated_at
    return {"status": before_status}


def cancel_invoice(invoice: Invoice) -> dict:
    """Cancel a not-yet-paid invoice without payments. Returns the ``before``
    diff dict."""
    from .reading_impact import resolve_on_cancel

    def release_and_resolve(locked):
        release_credit_applications(locked.pk)
        resolve_on_cancel(invoice=locked)

    def refusal(locked):
        if Payment.objects.filter(invoice_id=locked.pk).exists():
            return "Invoices with recorded payments cannot be cancelled. Correct the invoice instead."
        if locked.status == InvoiceStatus.PAID and (
            locked.total_chf != 0 or not locked.items.filter(item_type="demand").exists()
            or locked.participant.anonymized_at or _uses_credit(locked) or locked.credits.exists()
        ):
            return "Paid invoices cannot be cancelled. Correct the invoice instead."
        return None

    return _lock_and_transition(
        invoice,
        allowed_from={InvoiceStatus.DRAFT, InvoiceStatus.APPROVED, InvoiceStatus.SENT, InvoiceStatus.PAID},
        to_status=InvoiceStatus.CANCELLED,
        invalid_message=lambda current: (
            "Invoice is already cancelled." if current == InvoiceStatus.CANCELLED
            else "Paid invoices cannot be cancelled. Correct the invoice instead."
        ),
        guard=refusal,
        on_transition=release_and_resolve,
    )


def invoice_vat_mode(invoice: Invoice) -> str:
    """The VAT mode an invoice was issued under, worked out from its fields:
    ``Invoice`` does not store it and ``Zev.vat_mode`` may have changed since."""
    if invoice.embedded_vat_chf is not None:
        return VatMode.INCLUSIVE
    if invoice.vat_base_chf is not None or invoice.vat_chf != 0:
        return VatMode.REGISTERED
    return VatMode.NOT_REGISTERED


def _remaining_vat_share(
    source_vat: Decimal, source_total: Decimal, credited_amount: Decimal, amount: Decimal, credited_vat: Decimal,
) -> Decimal:
    """Allocate the rounded cumulative share less VAT on issued credits."""
    # Imports can carry payments that exceed the invoice total.
    before = min(credited_amount, source_total)
    after = min(credited_amount + amount, source_total)
    vat = abs(source_vat)
    previous_target = (vat * before / source_total).quantize(_CENT, rounding=ROUND_HALF_UP)
    target = (vat * after / source_total).quantize(_CENT, rounding=ROUND_HALF_UP)
    sign = -1 if source_vat < 0 else 1
    # Earlier excess reduces what is left. Earlier shortfalls are left for
    # reconciliation instead of being assigned to the current note.
    allocation = max(_ZERO, target - max(previous_target, sign * credited_vat))
    return sign * allocation if allocation else _ZERO


def _credit_vat_split(
    source: Invoice, amount: Decimal, *, credited_amount: Decimal, credited_vat: Decimal,
    credited_embedded_vat: Decimal,
) -> dict:
    """Allocate stored VAT cumulatively using credit amounts before rounding.

    The source has a positive payable total. Registered and inclusive sources
    use their charged and embedded VAT respectively.
    """
    mode = invoice_vat_mode(source)
    vat_chf, embedded = _ZERO, None
    if mode == VatMode.REGISTERED:
        vat_chf = _remaining_vat_share(source.vat_chf, source.total_chf, credited_amount, amount, credited_vat)
    elif mode == VatMode.INCLUSIVE:
        embedded = _remaining_vat_share(
            source.embedded_vat_chf, source.total_chf, credited_amount, amount, credited_embedded_vat,
        )
    return {"vat_mode": mode, "vat_rate": source.vat_rate, "vat_chf": vat_chf, "embedded_vat_chf": embedded}


def _credited_totals(invoice_pk) -> dict[str, Decimal]:
    totals = Credit.objects.filter(source_invoice_id=invoice_pk).aggregate(
        credited_amount=Sum(F("amount_chf") - F("rounding_chf"), default=_ZERO),
        credited_vat=Sum("vat_chf", default=_ZERO),
        credited_embedded_vat=Sum("embedded_vat_chf", default=_ZERO),
    )
    # SQLite sums decimals as floats. Restore the precision of the cent values.
    return {name: value.quantize(_CENT) for name, value in totals.items()}


def correct_invoice(
    invoice: Invoice, *, kind: str, reason: str, amount_chf: Decimal | None = None, user=None,
    expected_credit_count: int | None = None,
) -> dict:
    """Correct an invoice that received money by issuing a credit note.

    Returns the ``before`` diff dict with the new ``credit`` under its own key
    (``None`` when the reversal of a credit-only invoice has no cash to give
    back) and the ``released_chf`` of credit freed again.

    * ``reversal``: credits the cash received, less any earlier partial credit,
      subject to the community's rounding rule. It cancels the invoice and
      releases the credit that was applied to it. An invoice
      settled entirely by credit is cancelled and releases its credit without
      issuing a credit note. The period can then be regenerated.
    * ``adjustment``: credits ``amount_chf`` (up to the cash received and not
      yet credited) and leaves the invoice as it is. Applied credit is not
      creditable: reverse and regenerate instead.

    Only a ``paid`` invoice, or a ``sent`` one with payments, qualifies: a sent
    invoice nobody paid is simply cancelled. A producer payout (total ≤ 0) is
    out of scope.
    """
    reason = (reason or "").strip()
    with transaction.atomic():
        # Credit numbering locks the ZEV after the invoice. Anonymisation takes
        # those rows in reverse order, under the exclusive participant-link lock.
        lock_participant_links(invoice.zev_id, shared=True)
        lock_zev_key_share(invoice.zev_id)
        locked = Invoice.objects.select_for_update(of=("self",)).select_related("zev", "participant__party").get(pk=invoice.pk)
        # Notes are never removed, so their count identifies what the manager reviewed.
        if (kind == CreditKind.ADJUSTMENT and expected_credit_count is not None
                and locked.credits.count() != expected_credit_count):
            raise InvoiceConflict("Credit notes changed. Check them before correcting again.", code="invoice_credits_changed")
        received = paid_chf(locked.pk)
        if locked.status not in (InvoiceStatus.SENT, InvoiceStatus.PAID):
            _mirror_status(invoice, locked)
            raise InvoiceWorkflowError(
                "Invoice is already cancelled." if locked.status == InvoiceStatus.CANCELLED
                else "Only paid invoices, or sent invoices with payments, can be corrected. "
                     "Cancel an invoice that has no payments instead."
            )
        if locked.status == InvoiceStatus.SENT and received <= 0:
            raise InvoiceWorkflowError(
                "Only paid invoices, or sent invoices with payments, can be corrected. "
                "Cancel a sent invoice that has no payments instead."
            )
        if locked.total_chf <= 0:
            raise InvoiceWorkflowError("Invoices with nothing to collect (payouts) cannot be corrected.")
        if kind not in CreditKind.values:
            raise InvoiceWorkflowError("Unknown correction kind.")
        if not reason:
            raise InvoiceWorkflowError("A reason is required.")

        credited = _credited_totals(locked.pk)
        creditable = received - credited["credited_amount"]
        has_applications = CreditApplication.objects.filter(invoice_id=locked.pk, released_at__isnull=True).exists()
        if kind == CreditKind.REVERSAL:
            amount = creditable
            if amount <= 0 and not has_applications:
                raise InvoiceWorkflowError("Everything received for this invoice has already been credited.")
        else:
            if amount_chf is None or amount_chf <= 0:
                raise InvoiceWorkflowError("The credit amount must be positive.")
            if amount_chf > creditable:
                raise InvoiceWorkflowError(f"The credit exceeds the creditable amount of CHF {creditable:.2f}.")
            amount = amount_chf

        # The credit note is rounded like an invoice (``Zev.invoice_rounding``).
        # The cap above and the VAT split work on the exact ``amount``; only the
        # note's payable figure carries the rounding.
        rounding = rounding_difference(amount, rounding_step(locked.zev)) if amount > 0 else Decimal("0")
        if amount > 0 and amount + rounding <= 0:
            if kind == CreditKind.ADJUSTMENT:
                raise InvoiceWorkflowError(
                    "The credit rounds to CHF 0.00. Enter at least CHF 0.03.", code="credit_rounds_to_zero",
                )
            # The remaining credit rounds to zero.
            amount, rounding = Decimal("0"), Decimal("0")

        credit = None
        if amount > 0:
            credit = Credit.objects.create(
                credit_number=locked.zev.next_credit_note_number(),
                zev=locked.zev, participant=locked.participant, kind=kind, source_invoice=locked,
                reason=reason, amount_chf=amount + rounding, rounding_chf=rounding,
                issuer=locked.issuer, recipient=locked.recipient,
                **pending_pdf(), created_by=user,
                **_credit_vat_split(
                    locked, amount, credited_amount=credited["credited_amount"], credited_vat=credited["credited_vat"],
                    credited_embedded_vat=credited["credited_embedded_vat"],
                ),
            )
        before_status = locked.status
        released = Decimal("0")
        if kind == CreditKind.REVERSAL:
            locked.status = InvoiceStatus.CANCELLED
            locked.updated_at = timezone.now()
            locked.save(update_fields=["status", "updated_at"])
            released = release_credit_applications(locked.pk)
            from .reading_impact import resolve_on_cancel
            resolve_on_cancel(invoice=locked)
        if credit is not None:
            # The render reads the committed credit, so it is queued once it is there.
            from .tasks import generate_credit_pdf_task
            transaction.on_commit(lambda: generate_credit_pdf_task.delay(str(credit.pk)), robust=True)

    _mirror_status(invoice, locked)
    return {"status": before_status, "credit": credit, "released_chf": released}


def refund_credit(
    credit: Credit, *, expected_remaining_chf: Decimal, expected_refunded_chf: Decimal,
    refunded_on, note: str = "", user=None,
) -> dict:
    """Pay out what remains of a credit instead of setting it against an
    invoice. Returns ``{"amount": Decimal}`` for the audit event.

    The whole remainder is booked at once (``refunded_chf += remaining``), so
    the credit reads ``refunded``. Credit held by a draft counts as applied: it
    is not refundable until that draft is deleted or cancelled.
    """
    with transaction.atomic():
        # Restore and purge take the ZEV before its credits. The audit needs the ZEV too.
        lock_zev_key_share(credit.zev_id)
        locked = Credit.objects.select_for_update().get(pk=credit.pk)
        remaining = credit_remaining(locked.pk).quantize(_CENT)
        # A released draft can restore the same remainder, so compare the refunded total too.
        if remaining != expected_remaining_chf or locked.refunded_chf != expected_refunded_chf:
            raise InvoiceConflict("The credit balance changed. Check the amount paid out.", code="credit_balance_changed")
        if remaining <= 0:
            raise InvoiceWorkflowError("Nothing remains to refund.")
        if refunded_on > timezone.localdate():
            raise InvoiceWorkflowError("The refund date cannot be in the future.")
        locked.refunded_chf += remaining
        locked.refunded_on = refunded_on
        locked.refund_note = (note or "").strip()
        locked.save(update_fields=["refunded_chf", "refunded_on", "refund_note"])

    credit.refunded_chf = locked.refunded_chf
    credit.refunded_on = locked.refunded_on
    credit.refund_note = locked.refund_note
    return {"amount": remaining}


def record_email_delivery(invoice: Invoice, sent_at, *, document: bytes | None = None) -> str:
    """Record a successful email delivery on the invoice.

    Stamps ``sent_at`` and auto-transitions approved → sent (other statuses
    are left unchanged). Returns the status the invoice *actually* had in
    the database at that moment — not the possibly-stale status on the
    passed-in ``invoice``, which the caller (the email Celery task) loaded
    well before a slow SMTP send completed.

    Unlike the guarded transitions above, this never raises: an email that
    was delivered after the invoice was independently cancelled or paid is
    still worth recording — the message really was sent — it just must not
    resurrect a status that decision already moved past (#572).

    ``document`` is the exact PDF that was attached to the email. On the first
    delivery it becomes the invoice's document in the participant's inbox,
    whatever the invoice's status has become since: the participant has it.
    """
    with transaction.atomic():
        locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
        previous_status = locked.status
        first_delivery = locked.sent_at is None
        locked.sent_at = sent_at
        locked.updated_at = timezone.now()
        update_fields = ["sent_at", "updated_at"]
        if locked.status == InvoiceStatus.APPROVED:
            locked.status = InvoiceStatus.SENT
            update_fields.append("status")
        locked.save(update_fields=update_fields)

    invoice.status = locked.status
    invoice.sent_at = locked.sent_at
    invoice.updated_at = locked.updated_at
    delivered = None
    if first_delivery:
        delivered = inbox_producers.deliver_sent_invoice(invoice, body=document, delivered_at=sent_at)
    # A resend, or a delivery after the invoice was cancelled, tells the participant nothing new.
    if first_delivery and locked.status == InvoiceStatus.SENT:
        notification_producers.notify_invoice_sent(invoice, delivered)
    return previous_status


def can_delete_invoice(invoice: Invoice) -> bool:
    """Non-admins may only delete draft or cancelled invoices that were never
    approved: an issued invoice keeps its number for good (ADR 0037)."""
    return (
        invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)
        and invoice.approved_at is None
    )


def _received(invoice: Invoice) -> tuple[bool, Decimal]:
    """Whether payments exist, and their sum: annotation, else prefetch, else query."""
    if "paid_sum" in invoice.__dict__:
        return invoice.paid_sum is not None, (invoice.paid_sum or _ZERO).quantize(_CENT)
    payments = getattr(invoice, "_prefetched_objects_cache", {}).get("payments")
    if payments is not None:
        return bool(payments), sum((p.amount_chf for p in payments), Decimal("0"))
    total = Payment.objects.filter(invoice_id=invoice.pk).aggregate(total=Sum("amount_chf"))["total"]
    return total is not None, (total or _ZERO).quantize(_CENT)


def _credited(invoice: Invoice) -> tuple[bool, Decimal]:
    """Whether credit notes exist, and their sum before rounding."""
    if "credited_sum" in invoice.__dict__:
        return invoice.credited_sum is not None, (invoice.credited_sum or _ZERO).quantize(_CENT)
    credits = getattr(invoice, "_prefetched_objects_cache", {}).get("credits")
    if credits is not None:
        return bool(credits), sum((c.amount_chf - c.rounding_chf for c in credits), Decimal("0"))
    total = Credit.objects.filter(source_invoice_id=invoice.pk).aggregate(
        total=Sum(F("amount_chf") - F("rounding_chf"))
    )["total"]
    return total is not None, (total or _ZERO).quantize(_CENT)


def _uses_credit(invoice: Invoice) -> bool:
    """Whether unreleased credit is set against the invoice: annotation, else prefetch, else query."""
    if "uses_credit" in invoice.__dict__:
        return invoice.uses_credit
    applications = getattr(invoice, "_prefetched_objects_cache", {}).get("credit_applications")
    if applications is not None:
        return any(a.released_at is None for a in applications)
    return CreditApplication.objects.filter(invoice_id=invoice.pk, released_at__isnull=True).exists()


def _may_write(user, zev) -> bool:
    """A manager of the ZEV, which must be enabled unless the user is an admin."""
    return access.can_manage(user, zev) and (user.is_admin or zev.disabled_at is None)


def _delete_blocker(invoice: Invoice, user, *, has_credits: bool, has_payments: bool) -> str | None:
    """Credit notes and payments block admins too; the status guard does not (ADR 0037)."""
    if has_credits:
        return "credits"
    if has_payments:
        return "payments"
    if not user.is_admin and not can_delete_invoice(invoice):
        return "status"
    return None


def delete_refusal(invoice: Invoice, user) -> str | None:
    """Why ``user`` may not delete the locked ``invoice`` row (``scope``,
    ``disabled``, ``credits``, ``payments``, ``status``), or ``None``.
    ``allowed_actions`` offers ``delete`` by the same :func:`_delete_blocker`."""
    if not access.can_manage(user, invoice.zev):
        return "scope"
    if not user.is_admin and invoice.zev.disabled_at is not None:
        return "disabled"
    return _delete_blocker(
        invoice, user,
        has_credits=Credit.objects.filter(source_invoice_id=invoice.pk).exists(),
        has_payments=Payment.objects.filter(invoice_id=invoice.pk).exists(),
    )


EMAILABLE_STATUSES = frozenset({InvoiceStatus.APPROVED, InvoiceStatus.SENT})
# Billing → Emails lists paid invoices too and offers Retry on their failed attempts.
EMAIL_RETRY_STATUSES = EMAILABLE_STATUSES | {InvoiceStatus.PAID}


def allowed_actions(invoice: Invoice, user) -> list[str]:
    """Return the invoice actions offered to this user.

    An offer, not the authorization: every write endpoint rechecks.
    """
    if not _may_write(user, invoice.zev):
        return []
    status = invoice.status
    has_payments, received = _received(invoice)
    has_credits, credited = _credited(invoice)
    due = amount_due(invoice)
    actions = []
    if status == InvoiceStatus.DRAFT and not market_approval_blocked(invoice):
        actions.append("approve")
    if status == InvoiceStatus.APPROVED:
        actions.append("mark_sent")
    if status in EMAILABLE_STATUSES and not invoice.participant.anonymized_at:
        actions.append("send_email")
    if status == InvoiceStatus.SENT:
        actions.append("mark_paid")
        if due > 0 and due - received > 0:
            actions.append("record_payment")
    # correct_invoice: paid, or sent with money received; never a payout.
    if (status == InvoiceStatus.PAID or (status == InvoiceStatus.SENT and received > 0)) and invoice.total_chf > 0:
        if received - credited > 0:
            actions += ["correct", "adjust"]
        elif _uses_credit(invoice):
            actions.append("correct")
    if _delete_blocker(invoice, user, has_credits=has_credits, has_payments=has_payments) is None:
        actions.append("delete")
    return actions


def credit_allowed_actions(credit: Credit, user) -> list[str]:
    """For a user who may write to the credit's ZEV: ``generate_pdf`` while there
    is no document and none on its way, ``refund`` while something remains
    (:func:`refund_credit`)."""
    if not _may_write(user, credit.zev):
        return []
    actions = []
    if not credit.pdf_file and credit.pdf_status != InvoicePdfStatus.PENDING:
        actions.append("generate_pdf")
    if credit.remaining() > 0:
        actions.append("refund")
    return actions
