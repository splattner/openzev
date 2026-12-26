"""Settle invoice jobs that a killed worker left unfinished (ADR 0059).

Pending work has a deadline that a running job keeps moving. The sweep records
what happened to work past it; it never renders, sends or requeues.
"""
import logging
from datetime import timedelta
from time import monotonic

from django.conf import settings
from django.db.models import F, OuterRef, Q, Subquery
from django.utils import timezone

from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event
from config.logging import Event
from notifications import producers as notification_producers

from .models import Credit, EmailLog, Invoice, InvoiceGenerationRun, InvoicePdfStatus, InvoiceStatus

logger = logging.getLogger(__name__)

# A queued job may wait behind the longest other one, a backup. This is also
# well past the hour after which Valkey redelivers what a killed worker had
# fetched but not started.
QUEUED_FOR = timedelta(seconds=max(4 * 60 * 60, int(settings.BACKUP_RUNNER_TIMEOUT_S) + 60 * 60))
# Between two signs of life a running job renders one PDF, bills one
# participant or sends one email: seconds, not minutes.
RUNNING_FOR = timedelta(minutes=30)
_RENEW_EVERY_S = 300


def queued_deadline():
    return timezone.now() + QUEUED_FOR


def running_deadline():
    return timezone.now() + RUNNING_FOR


def pending_pdf() -> dict:
    """The fields that mark a document's render as queued."""
    return {"pdf_status": InvoicePdfStatus.PENDING, "pdf_pending_until": queued_deadline()}


class Heartbeat:
    """Moves the deadlines of a running job: its run, and the PDFs it still has to render.

    Call it before each step. It writes at once, then at most every five minutes.
    """

    def __init__(self, *, run_id=None, invoice_ids=()):
        self._run_id = run_id
        self._invoice_ids = invoice_ids
        self._written_at = None

    def __call__(self) -> None:
        if self._written_at is not None and monotonic() - self._written_at < _RENEW_EVERY_S:
            return
        deadline = running_deadline()
        if self._run_id:
            InvoiceGenerationRun.objects.filter(pk=self._run_id).update(alive_until=deadline)
        if self._invoice_ids:
            Invoice.objects.filter(pk__in=self._invoice_ids, pdf_status=InvoicePdfStatus.PENDING).update(
                pdf_pending_until=deadline,
            )
        self._written_at = monotonic()


def _audit(*, target, zev, target_type, display, action_type, summary, metadata, status=AuditEventStatus.FAILED) -> None:
    """The state is already settled; a failed audit write must not stop the sweep."""
    try:
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type=action_type,
            target_type=target_type,
            target=target,
            target_id=str(target.pk),
            target_display=display,
            zev=zev,
            summary=summary,
            status=status,
            source=AuditEventSource.CELERY,
            metadata={"stale": True, **metadata},
        )
    except Exception:
        logger.exception(Event.AUDIT_FAILED, extra={"zev_id": zev.pk})


def _fail_lost_pdfs(model, now, *, action_type, number_field, noun) -> int:
    # Marked pending by a version without deadlines, so its age is unknown: start the clock now.
    model.objects.filter(pdf_status=InvoicePdfStatus.PENDING, pdf_pending_until__isnull=True).update(
        pdf_pending_until=now + QUEUED_FOR,
    )
    lost = model.objects.filter(pdf_status=InvoicePdfStatus.PENDING, pdf_pending_until__lte=now)
    failed = 0
    for document in list(lost.select_related("zev")):
        if not lost.filter(pk=document.pk).update(pdf_status=InvoicePdfStatus.FAILED):
            continue
        failed += 1
        number = getattr(document, number_field)
        logger.warning(Event.JOB_STALLED, extra={f"{model._meta.model_name}_id": document.pk, "zev_id": document.zev_id})
        _audit(
            target=document, zev=document.zev, target_type=model._meta.label, display=number,
            action_type=action_type, summary=f"PDF generation for {noun} {number} was interrupted.", metadata={},
        )
    return failed


def _audit_email(log, *, action_type, outcome, delivery, **fields) -> None:
    # No recipient: the participant may have been archived since.
    invoice = log.invoice
    _audit(
        target=invoice, zev=invoice.zev, target_type="invoices.Invoice", display=invoice.invoice_number,
        action_type=action_type, summary=f"Invoice email for {invoice.invoice_number} {outcome}.",
        metadata={"email_log_id": str(log.pk), "delivery": delivery}, **fields,
    )


def _settle(lost, event, **fields):
    """Update each attempt that is still in the state ``lost`` describes, and yield it."""
    for log in list(lost.select_related("invoice__zev")):
        if lost.filter(pk=log.pk).update(**fields):
            logger.warning(event, extra={"invoice_id": log.invoice_id, "email_log_id": log.pk, "zev_id": log.invoice.zev_id})
            yield log


def _settle_lost_emails(now) -> dict:
    from .workflow import record_email_delivery

    counts = {"unsent": 0, "uncertain": 0, "delivered": 0}
    pending = EmailLog.objects.filter(status=EmailLog.Status.PENDING)

    # Failing the attempt also stops a late worker: it can no longer claim it.
    unsent = pending.filter(send_started_at__isnull=True, pending_until__lte=now)
    for log in _settle(
        unsent, Event.JOB_STALLED, status=EmailLog.Status.FAILED, error_code=EmailLog.ErrorCode.INTERRUPTED,
    ):
        counts["unsent"] += 1
        _audit_email(
            log, action_type="invoice.email_task", outcome="was interrupted before it was sent", delivery="not_sent",
        )

    uncertain = pending.filter(
        Q(send_started_at__isnull=False, pending_until__lte=now)
        # Versions without deadlines wrote the row only when they were about to send.
        | Q(pending_until__isnull=True, created_at__lte=now - RUNNING_FOR)
    )
    for log in _settle(uncertain, Event.EMAIL_UNCONFIRMED, status=EmailLog.Status.UNKNOWN):
        counts["uncertain"] += 1
        _audit_email(
            log, action_type="invoice.email_sent", delivery="unknown",
            outcome="was interrupted while it was being sent; whether it was delivered is unknown",
        )

    # Sent, but the worker died before it could say so on the invoice. An email
    # from before the approval carried the draft and does not count.
    newest = EmailLog.objects.filter(invoice=OuterRef("invoice")).order_by("-created_at", "-id").values("pk")[:1]
    delivered = EmailLog.objects.filter(
        pk=Subquery(newest), status=EmailLog.Status.SENT, sent_at__lte=now - RUNNING_FOR,
        invoice__status=InvoiceStatus.APPROVED, invoice__participant__anonymized_at__isnull=True,
    ).exclude(invoice__approved_at__gt=F("sent_at"))
    for log in delivered.select_related("invoice__zev", "invoice__participant__party"):
        try:
            record_email_delivery(log.invoice, log.sent_at)
        except Exception:
            logger.exception(Event.DELIVERY_FAILED, extra={"invoice_id": log.invoice_id, "email_log_id": log.pk})
            continue
        counts["delivered"] += 1
        _audit_email(
            log, action_type="invoice.email_sent", status=AuditEventStatus.SUCCESS, delivery="sent",
            outcome="had been sent; the invoice is now marked as sent",
        )
    return counts


def _report_lost_runs(now) -> int:
    lost = InvoiceGenerationRun.objects.filter(alive_until__lte=now)
    reported = 0
    for run in list(lost.select_related("zev")):
        if not lost.filter(pk=run.pk).delete()[0]:
            continue
        reported += 1
        zev, period = run.zev, {"period_start": str(run.period_start), "period_end": str(run.period_end)}
        logger.warning(Event.JOB_STALLED, extra={"zev_id": zev.pk})
        notification_producers.notify_invoice_generation_failed(zev, **period)
        _audit(
            target=zev, zev=zev, target_type="zev.Zev", display=zev.name, action_type="invoice.generate_all",
            summary=f"Invoice generation for ZEV {zev.name} was interrupted. Some invoices may be missing.",
            metadata={**period, "aborted": True},
        )
    return reported


def sweep() -> dict:
    """Settle every invoice job past its deadline, across all ZEVs."""
    now = timezone.now()
    return {
        "invoice_pdfs": _fail_lost_pdfs(
            Invoice, now, action_type="invoice.generate_pdf", number_field="invoice_number", noun="invoice",
        ),
        "credit_pdfs": _fail_lost_pdfs(
            Credit, now, action_type="credit.generate_pdf", number_field="credit_number", noun="credit note",
        ),
        "emails": _settle_lost_emails(now),
        "generation_runs": _report_lost_runs(now),
    }
