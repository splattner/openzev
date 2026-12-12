"""Replace an unpaid issued invoice without leaving it cancelled on failure."""

from django.db import transaction

from .engine import generate_invoice, lock_invoice_generation
from .models import Invoice, InvoiceStatus
from .workflow import InvoiceWorkflowError, cancel_invoice


@transaction.atomic
def replace_invoice(invoice: Invoice) -> tuple[Invoice, dict]:
    lock_invoice_generation(invoice.zev_id, invoice.participant_id)
    original = Invoice.objects.select_for_update(of=("self",)).get(pk=invoice.pk)
    if original.status not in (InvoiceStatus.APPROVED, InvoiceStatus.SENT):
        raise InvoiceWorkflowError("Only unpaid issued invoices can be replaced. Regenerate a draft or correct a paid invoice instead.")
    # Legacy issued rows also need the marker that keeps them during generation.
    if original.approved_at is None:
        original.approved_at = original.sent_at or original.updated_at
        original.save(update_fields=["approved_at"])
    before = cancel_invoice(original)
    replacement = generate_invoice(invoice.participant, original.period_start, original.period_end)
    return replacement, before
