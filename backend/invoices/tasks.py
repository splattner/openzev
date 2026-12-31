"""Celery tasks for async invoice operations."""
import logging
from contextlib import suppress
from billiard.exceptions import SoftTimeLimitExceeded
from celery import shared_task
from celery.exceptions import Retry
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, get_connection
from django.db import DataError, transaction
from django.utils import timezone as djtimezone
from config.job_alerts import mark_job_failed
from config.logging import Event
from config.safe_format import render_with_fallback
from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event
from notifications import producers as notification_producers

from inbox import producers as inbox_producers
from inbox.links import inbox_url

from . import email_attempts, job_recovery
from .email_context import build_invoice_email_context

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def send_invoice_email_task(self, invoice_id: str, recipient_email: str = None, email_log_id: str = None):
    """Send an invoice PDF by email to the participant.

    ``email_log_id`` names the attempt recorded when this job was queued. Jobs
    queued by an older version have none and record theirs just before sending.
    """
    try:
        _send_invoice_email(self, invoice_id, recipient_email, email_log_id)
    except Retry:
        raise
    except BaseException:
        # Does nothing once the message went to the mail server.
        if email_log_id:
            email_attempts.fail_unsent(email_log_id, "The email could not be prepared.")
        raise


def _send_invoice_email(self, invoice_id, recipient_email, email_log_id):
    from accounts.models import AppSettings
    from .document_parties import copy_for_render
    from .models import Invoice, EmailLog, InvoicePdfStatus, InvoiceStatus
    from .pdf import (
        InvoicePdfSupersededError, pdf_status_guard, save_invoice_pdf, validate_issued_payment, _format_date_value,
    )
    from .workflow import InvoicePaymentError, record_email_delivery

    try:
        invoice = Invoice.objects.select_related("participant__party", "zev").get(pk=invoice_id)
    except Invoice.DoesNotExist:
        logger.error(Event.INVOICE_MISSING, extra={"invoice_id": invoice_id})
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.email_task",
            target_type="invoices.Invoice",
            target_id=str(invoice_id),
            target_display=str(invoice_id),
            summary=f"Invoice email task failed: invoice {invoice_id} not found.",
            status=AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
        )
        return

    # Delivered twice, replaced by a newer send, or already given up by the sweep.
    if email_log_id and not email_attempts.start(email_log_id):
        logger.info(Event.EMAIL_SUPERSEDED, extra={
            "invoice_id": invoice.pk, "email_log_id": email_log_id, "zev_id": invoice.zev_id,
        })
        return

    def close_attempt(message, **fields):
        if email_log_id:
            email_attempts.fail_unsent(email_log_id, message, **fields)

    def skip_if_archived(*, recheck=False):
        archived = (
            Invoice.objects.filter(pk=invoice.pk, participant__anonymized_at__isnull=False).exists()
            if recheck else invoice.participant.anonymized_at is not None
        )
        if not archived:
            return False
        close_attempt("The participant was archived before the email was sent.")
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.email_task",
            target_type="invoices.Invoice",
            target=invoice,
            target_id=str(invoice.pk),
            target_display=invoice.invoice_number,
            summary="Skipped invoice email for an archived membership.",
            status=AuditEventStatus.DENIED,
            source=AuditEventSource.CELERY,
            metadata={"reason": "already_anonymized"},
        )
        return True

    # A queued retry can carry the old address even after the contact was removed.
    if skip_if_archived():
        return
    # Checked again under the invoice lock in claim().
    if invoice.status == InvoiceStatus.CANCELLED:
        close_attempt("", error_code=EmailLog.ErrorCode.CANCELLED)
        logger.info(Event.EMAIL_SUPERSEDED, extra={
            "invoice_id": invoice.pk, "email_log_id": email_log_id, "zev_id": invoice.zev_id,
        })
        return

    try:
        if not invoice.pdf_file:
            save_invoice_pdf(invoice)
        elif invoice.reference_type != "NON":
            validate_issued_payment(invoice, *copy_for_render(invoice))
    except InvoicePdfSupersededError as exc:
        if self.request.retries >= self.max_retries:
            record_audit_event(
                action_category=AuditActionCategory.INVOICE,
                action_type="invoice.email_task",
                target_type="invoices.Invoice",
                target=invoice,
                target_id=str(invoice.pk),
                target_display=invoice.invoice_number,
                summary=(
                    f"Invoice email task failed for {invoice.invoice_number}: "
                    "PDF publication conflicts exhausted all retries."
                ),
                status=AuditEventStatus.FAILED,
                source=AuditEventSource.CELERY,
            )
        elif email_log_id:
            email_attempts.requeue(email_log_id)
        raise self.retry(exc=exc, countdown=60)
    except InvoicePaymentError as exc:
        if skip_if_archived(recheck=True):
            return
        if not invoice.pdf_file:
            Invoice.objects.filter(pdf_status_guard(invoice)).update(pdf_status=InvoicePdfStatus.FAILED)
        if email_log_id:
            close_attempt(exc.user_message, payment_error=exc.details)
        else:
            EmailLog.objects.create(
                invoice=invoice, recipient=recipient_email or invoice.participant.email,
                subject=invoice.invoice_number, status=EmailLog.Status.FAILED,
                error_message=exc.user_message, payment_error=exc.details,
            )
        record_audit_event(
            action_category=AuditActionCategory.INVOICE, action_type="invoice.email_task",
            target=invoice, target_type="invoices.Invoice", target_id=str(invoice.pk),
            target_display=invoice.invoice_number, status=AuditEventStatus.FAILED,
            summary=f"Invoice email blocked: {exc}", source=AuditEventSource.CELERY,
        )
        return
    except Invoice.DoesNotExist:
        logger.info(Event.INVOICE_DELETED, extra={"invoice_id": invoice_id, "zev_id": invoice.zev_id})
        return

    recipient = recipient_email or invoice.participant.email
    if not recipient:
        close_attempt("No email address available.")
        logger.warning(Event.NO_RECIPIENT, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.email_task",
            target_type="invoices.Invoice",
            target=invoice,
            target_id=str(invoice.pk),
            target_display=invoice.invoice_number,
            summary=f"Invoice email task failed for {invoice.invoice_number}: no recipient email.",
            status=AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
        )
        return

    app_settings = AppSettings.load()
    formatted_period_start = _format_date_value(invoice.period_start, app_settings.date_format_short)
    formatted_period_end = _format_date_value(invoice.period_end, app_settings.date_format_short)
    formatted_due_date = _format_date_value(invoice.due_date, app_settings.date_format_short) if invoice.due_date else ""

    from .models import EmailTemplate, invoice_email_defaults

    template_ctx = build_invoice_email_context(
        invoice_number=invoice.invoice_number,
        zev_name=invoice.zev.name,
        participant_name=invoice.participant.full_name,
        period_start=formatted_period_start,
        period_end=formatted_period_end,
        due_date=formatted_due_date,
        total_chf=invoice.total_chf,
        amount_due_chf=invoice.amount_due_chf,
        inbox_url=inbox_url(invoice.participant),
    )

    # Resolution order: per-ZEV override → admin global override → shipped default
    # in the ZEV's invoice language (an override applies to every language).
    defaults = invoice_email_defaults(invoice.zev.invoice_language)
    global_override = EmailTemplate.objects.filter(template_key="invoice_email").first()
    global_subject = global_override.subject if global_override else defaults["subject"]
    global_body = global_override.body if global_override else defaults["body"]

    subject_tpl = invoice.zev.email_subject_template or global_subject
    body_tpl = invoice.zev.email_body_template or global_body

    def _log_fallback(exc):
        logger.warning(Event.TEMPLATE_FALLBACK, extra={"zev_id": invoice.zev_id}, exc_info=exc)

    subject = render_with_fallback(subject_tpl, defaults["subject"], template_ctx, on_error=_log_fallback)
    body = render_with_fallback(body_tpl, defaults["body"], template_ctx, on_error=_log_fallback)

    # PDF rendering can take long enough for the membership to be archived.
    # Dispatch starts here. Never hold a database lock across SMTP.
    if skip_if_archived(recheck=True):
        return

    # Kept: the inbox holds these exact bytes, not whatever the file is re-rendered to later.
    attachment = invoice.pdf_file.read()
    connection = get_connection()
    email = EmailMessage(subject=subject, body=body, to=[recipient], connection=connection)
    email.attach(f"invoice_{invoice.invoice_number}.pdf", attachment, "application/pdf")

    log = EmailLog.objects.get(pk=email_log_id) if email_log_id else email_attempts.adopt(invoice, recipient)
    if log is None:
        logger.info(Event.EMAIL_SUPERSEDED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        return
    log_fields = {"invoice_id": invoice.pk, "email_log_id": log.pk, "zev_id": invoice.zev_id}

    def record_event(*, summary, status, metadata, **fields):
        """The outcome of the send stands; a failed audit write must not change what follows it."""
        try:
            record_audit_event(
                action_category=AuditActionCategory.INVOICE,
                action_type="invoice.email_sent",
                target_type="invoices.Invoice",
                target=invoice,
                target_id=str(invoice.pk),
                target_display=invoice.invoice_number,
                summary=summary,
                status=status,
                source=AuditEventSource.CELERY,
                metadata={"recipient": recipient, "email_log_id": str(log.pk), **metadata},
                **fields,
            )
        except Exception:
            logger.exception(Event.AUDIT_FAILED, extra=log_fields)

    # Only a message that was certainly not accepted may be sent again without
    # asking (#576). Until the claim nothing has been handed over, so everything
    # that can fail or take time comes before it. From the claim on, silence
    # means that delivery is unknown, also to the sweep (job_recovery).
    claimed = False
    error_code = ""
    try:
        # Django rejects multiline headers during send. Check the expanded
        # value before a connection or claim, including substituted names.
        if "\r" in subject or "\n" in subject:
            error_code = EmailLog.ErrorCode.INVALID_SUBJECT
            raise ValueError("The invoice email subject contains a line break.")
        connection.open()
        claimed = email_attempts.claim(log.pk, invoice=invoice, subject=subject)
        if not claimed:
            logger.info(Event.EMAIL_SUPERSEDED, extra=log_fields)
            return
        sent = email.send()
        if type(sent) is not int or sent not in (0, 1):
            error_code = EmailLog.ErrorCode.UNEXPECTED_RESULT
            raise RuntimeError("The mail backend did not confirm delivery of one invoice email.")
        if sent == 0:
            error_code = EmailLog.ErrorCode.NOT_SENT
            raise email_attempts.InvoiceEmailNotSent("The mail backend sent no invoice email.")
    except Exception as exc:
        if claimed and not email_attempts.was_refused(exc):
            email_attempts.lose_track(log.pk, str(exc), error_code=error_code)
            logger.exception(Event.EMAIL_UNCONFIRMED, extra=log_fields)
            mark_job_failed()
            record_event(
                summary=f"Sending the invoice email for {invoice.invoice_number} failed; whether it was delivered is unknown.",
                status=AuditEventStatus.FAILED,
                metadata={"error": str(exc), "delivery": "unknown"},
            )
            return
        # Invalid input before handoff will fail again on the same data.
        retry = self.request.retries < self.max_retries and not isinstance(exc, (DataError, ValidationError, ValueError))
        still_open, next_attempt = email_attempts.fail_sending(
            log, str(exc), claimed=claimed, retry=retry, error_code=error_code,
        )
        logger.exception(Event.EMAIL_FAILED, extra=log_fields)
        record_event(
            summary=f"Invoice email send failed for {invoice.invoice_number}.",
            status=AuditEventStatus.FAILED,
            metadata={"error": str(exc)},
        )
        if not still_open:
            # Another copy of this job is sending the attempt, or the sweep or a
            # newer send closed it and a person may have acted on that.
            return
        if next_attempt is None:
            raise
        # Recorded before the wait, so that it does not read as a final failure.
        raise self.retry(exc=exc, countdown=60, args=(invoice_id, recipient, str(next_attempt.pk)), kwargs={})
    finally:
        # Saying goodbye does not change what happened to the message.
        with suppress(Exception):
            connection.close()

    sent_at = djtimezone.now()
    logger.info(Event.EMAIL_SENT, extra=log_fields)
    try:
        log.status = EmailLog.Status.SENT
        log.sent_at = sent_at
        log.save(update_fields=["status", "sent_at"])

        previous_status = record_email_delivery(invoice, sent_at, document=attachment)
    except Exception as exc:
        # A known-successful delivery must not be retried (it would resend
        # the message) or reported as an SMTP failure — whatever went wrong
        # here happened after the recipient already has the invoice. A log that
        # reached SENT stays that way, and the sweep brings the invoice in line.
        logger.exception(Event.DELIVERY_FAILED, extra=log_fields)
        mark_job_failed()
        record_event(
            summary=(
                f"Invoice email for {invoice.invoice_number} was sent to {recipient}, "
                f"but recording the delivery failed: {exc}. The invoice status may "
                f"need a manual check."
            ),
            status=AuditEventStatus.FAILED,
            metadata={"error": str(exc), "delivered": True},
        )
        return
    record_event(
        summary=f"Sent invoice email for {invoice.invoice_number} to {recipient}.",
        status=AuditEventStatus.SUCCESS,
        metadata={},
        changes={"status": {"before": previous_status, "after": invoice.status}},
    )


def _render_pdfs(invoices, *, run_id=None) -> int:
    """Render each invoice's PDF serially, returning how many failed.

    Prefetches line items once for the whole batch: callers pass either the
    engine's freshly built list or a period queryset, and neither is required
    to have items loaded. Per-invoice render failures are isolated: one
    participant with an address the QR library rejects must not cost the rest
    of the period its documents. A shared period-context failure prevents
    every invoice in that period from rendering and is not retried once per
    participant.

    ``run_id`` names the ``InvoiceGenerationRun`` this render belongs to.
    """
    from django.db.models import Q, prefetch_related_objects

    from .models import Invoice, InvoicePdfStatus
    from .pdf import InvoicePdfSupersededError, build_invoice_pdf_period_context, pdf_status_guard, save_invoice_pdf

    def set_pdf_status(invoice, pdf_state, pdf_status) -> None:
        """Update only if no workflow change or publication overtook this render."""
        try:
            Invoice.objects.filter(pdf_state).update(pdf_status=pdf_status)
        except Exception:
            logger.exception(Event.PDF_STATUS_FAILED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})

    invoices = list(invoices)
    keep_alive = job_recovery.Heartbeat(run_id=run_id, invoice_ids=[invoice.pk for invoice in invoices])
    prefetch_related_objects(invoices, "items")
    failed = 0
    period_contexts = {}
    failed_periods = set()
    for invoice in invoices:
        keep_alive()
        pdf_state = pdf_status_guard(invoice)
        key = (invoice.zev_id, invoice.period_start, invoice.period_end)
        if key in failed_periods:
            failed += 1
            set_pdf_status(invoice, pdf_state, InvoicePdfStatus.FAILED)
            continue

        if key not in period_contexts:
            try:
                period_contexts[key] = build_invoice_pdf_period_context(invoice)
            except SoftTimeLimitExceeded:
                raise
            except Exception as exc:
                mark_job_failed(exc)
                failed += 1
                failed_periods.add(key)
                set_pdf_status(invoice, pdf_state, InvoicePdfStatus.FAILED)
                logger.exception(Event.PDF_FAILED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
                continue

        try:
            save_invoice_pdf(invoice, period_context=period_contexts[key])
        except SoftTimeLimitExceeded:
            raise
        except (InvoicePdfSupersededError, Invoice.DoesNotExist):
            set_pdf_status(
                invoice, pdf_state & Q(pdf_status=InvoicePdfStatus.PENDING), InvoicePdfStatus.NONE,
            )
            logger.debug(Event.PDF_SUPERSEDED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        except Exception as exc:
            mark_job_failed(exc)
            failed += 1
            set_pdf_status(invoice, pdf_state, InvoicePdfStatus.FAILED)
            logger.exception(Event.PDF_FAILED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
    return failed


def _record_aborted_batch_event(
    *,
    action_type: str,
    zev,
    period_start: str,
    period_end: str,
    summary: str,
    extra_metadata: dict | None = None,
    run=None,
) -> None:
    """Record the FAILED audit event for a bulk ZEV task aborted mid-batch,
    and close its ``run``.

    Best-effort: an audit-write failure must not replace the original
    exception reaching Celery, so it is logged and swallowed here while the
    outer handler re-raises.
    """
    try:
        # Together: a run that stays behind is reported by the sweep.
        with transaction.atomic():
            if run is not None:
                run.delete()
            record_audit_event(
                action_category=AuditActionCategory.INVOICE,
                action_type=action_type,
                target_type="zev.Zev",
                target=zev,
                target_id=str(zev.id),
                target_display=zev.name,
                summary=summary,
                status=AuditEventStatus.FAILED,
                source=AuditEventSource.CELERY,
                metadata={
                    "period_start": period_start,
                    "period_end": period_end,
                    "aborted": True,
                    **(extra_metadata or {}),
                },
            )
    except Exception:
        logger.exception(Event.AUDIT_FAILED, extra={"zev_id": zev.pk})


@shared_task(bind=True, max_retries=1)
def generate_invoice_pdf_task(self, invoice_id: str):
    """Render one invoice's PDF off the request thread.

    A render takes seconds, so the single-invoice generate endpoint queues this
    rather than holding the response open for it.
    """
    from .models import Invoice

    try:
        invoice = Invoice.objects.select_related("participant__party", "zev").get(pk=invoice_id)
    except Invoice.DoesNotExist:
        logger.error(Event.INVOICE_MISSING, extra={"invoice_id": invoice_id})
        return

    if _render_pdfs([invoice]):
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.generate_pdf",
            target_type="invoices.Invoice",
            target=invoice,
            target_id=str(invoice.pk),
            target_display=invoice.invoice_number,
            summary=f"PDF generation failed for invoice {invoice.invoice_number}.",
            status=AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
        )


@shared_task(bind=True, max_retries=1)
def generate_credit_pdf_task(self, credit_id: str):
    """Render one credit note's PDF off the request thread (#388)."""
    from .credit_pdf import save_credit_pdf
    from .models import Credit, InvoicePdfStatus

    try:
        credit = Credit.objects.select_related("zev", "participant__party", "source_invoice").get(pk=credit_id)
    except Credit.DoesNotExist:
        logger.error(Event.CREDIT_MISSING, extra={"credit_id": credit_id})
        return

    Credit.objects.filter(pk=credit.pk, pdf_status=InvoicePdfStatus.PENDING).update(
        pdf_pending_until=job_recovery.running_deadline(),
    )
    try:
        body = save_credit_pdf(credit)
    except Credit.DoesNotExist:
        logger.info(Event.CREDIT_DELETED, extra={"credit_id": credit_id, "zev_id": credit.zev_id})
        return
    except SoftTimeLimitExceeded:
        raise
    except Exception as exc:
        logger.exception(Event.CREDIT_FAILED, extra={"credit_id": credit_id, "zev_id": credit.zev_id})
        mark_job_failed(exc)
        Credit.objects.filter(pk=credit.pk).update(pdf_status=InvoicePdfStatus.FAILED)
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="credit.generate_pdf",
            target_type="invoices.Credit",
            target=credit,
            target_id=str(credit.pk),
            target_display=credit.credit_number,
            summary=f"PDF generation failed for credit note {credit.credit_number}.",
            status=AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
        )
    else:
        # The participant's copy is made once, when the document first exists; a later
        # re-render by a manager finds the row and leaves it alone. Never raises.
        delivered = inbox_producers.deliver_credit_note(credit, body=body)
        if delivered is not None and delivered[1]:
            notification_producers.notify_documents_delivered([delivered[0]])


@shared_task(bind=True, max_retries=1)
def generate_zev_invoices_task(self, zev_id: str, period_start: str, period_end: str, run_id: str = None):
    """Generate invoices for all participants of a ZEV in the background.

    ``run_id`` names the ``InvoiceGenerationRun`` recorded when this was queued.
    It is deleted together with recording the outcome; one left behind is
    reported by the sweep. Jobs queued by an older version have none.
    """
    from datetime import date

    from zev.models import Zev
    from .engine import generate_invoices_for_zev
    from .models import Invoice, InvoiceGenerationRun

    try:
        zev = Zev.objects.get(pk=zev_id)
    except Zev.DoesNotExist:
        logger.error(Event.ZEV_MISSING, extra={"zev_id": zev_id})
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.generate_all",
            target_type="zev.Zev",
            target_id=str(zev_id),
            target_display=str(zev_id),
            summary=f"Bulk invoice generation failed: ZEV {zev_id} not found.",
            status=AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
        )
        return

    run = InvoiceGenerationRun.objects.filter(pk=run_id)
    if run_id and not run.update(alive_until=job_recovery.running_deadline()):
        # Finished before (Valkey can deliver a job twice), or reported as lost
        # while it waited. Managers may have billed the period again since, and
        # another run would replace those drafts.
        logger.info(Event.RUN_SUPERSEDED, extra={"zev_id": zev_id})
        return
    keep_alive = job_recovery.Heartbeat(run_id=run_id)

    start = date.fromisoformat(period_start)
    end = date.fromisoformat(period_end)
    try:
        # generate_invoices_for_zev isolates per-participant failures itself, so
        # nothing here needs to catch them (see engine.generate_invoices_for_zev).
        invoices, failures = generate_invoices_for_zev(zev, start, end, on_progress=keep_alive)
    except BaseException as exc:
        # Creation never returned — record the abort (see
        # _record_aborted_batch_event for the policy), then re-raise.
        logger.exception(Event.INVOICE_FAILED, extra={"zev_id": zev.pk})
        notification_producers.notify_invoice_generation_failed(zev, period_start, period_end)
        _record_aborted_batch_event(
            run=run,
            action_type="invoice.generate_all",
            zev=zev,
            period_start=period_start,
            period_end=period_end,
            summary=f"Invoice creation for ZEV {zev.name} aborted: {exc}.",
            extra_metadata={"phase": "creation"},
        )
        raise

    # Invoices are committed before their PDFs render, so a rendering abort
    # leaves usable draft rows behind; any invoice missing a PDF can still
    # get one later (generate-pdf, the email task, the bulk re-render).
    #
    # Marked pending before the batch starts: they were created a moment ago
    # with no document, and the operator watching the period must be able to
    # tell "about to be rendered" from "nobody ever asked".
    if invoices:
        Invoice.objects.filter(pk__in=[inv.pk for inv in invoices]).update(**job_recovery.pending_pdf())
    try:
        pdf_failed = _render_pdfs(invoices, run_id=run_id)
    except BaseException as exc:
        # Invoices (and some PDFs) may already be saved — record the abort,
        # then re-raise.
        logger.exception(Event.INVOICE_FAILED, extra={"zev_id": zev.pk, "generated": len(invoices)})
        notification_producers.notify_invoice_generation_failed(zev, period_start, period_end)
        _record_aborted_batch_event(
            run=run,
            action_type="invoice.generate_all",
            zev=zev,
            period_start=period_start,
            period_end=period_end,
            summary=(
                f"Invoice generation for ZEV {zev.name} aborted after "
                f"{len(invoices)} invoices were saved: {exc}."
            ),
            extra_metadata={"phase": "rendering", "invoice_count": len(invoices), "failures": failures},
        )
        raise

    logger.info(Event.INVOICES_GENERATED, extra={
        "zev_id": zev.pk, "generated": len(invoices), "failed": len(failures), "pdf_failed": pdf_failed,
    })
    summary = (
        f"Generated {len(invoices)} invoices for ZEV {zev.name}"
        + (f"; {len(failures)} participant(s) failed" if failures else "")
        + "."
    )
    with transaction.atomic():
        run.delete()
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.generate_all",
            target_type="zev.Zev",
            target=zev,
            target_id=str(zev.id),
            target_display=zev.name,
            summary=summary,
            status=AuditEventStatus.SUCCESS if not failures and pdf_failed == 0 else AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
            metadata={
                "period_start": period_start,
                "period_end": period_end,
                "invoice_count": len(invoices),
                "failures": failures,
                "pdf_failed": pdf_failed,
            },
        )
    notification_producers.notify_invoices_generated(
        zev, period_start, period_end, created=len(invoices), failed=len(failures)
    )


@shared_task(bind=True, max_retries=1)
def generate_zev_pdfs_task(self, zev_id: str, period_start: str, period_end: str):
    """Re-render PDFs for every invoice of a ZEV period.

    Invoices normally carry a PDF from generation; this re-renders the whole
    period to pick up a changed PDF template, and also fills the gap for any
    invoice whose PDF is missing.
    """
    from zev.models import Zev
    from .models import Invoice

    try:
        zev = Zev.objects.get(pk=zev_id)
    except Zev.DoesNotExist:
        logger.error(Event.ZEV_MISSING, extra={"zev_id": zev_id})
        record_audit_event(
            action_category=AuditActionCategory.INVOICE,
            action_type="invoice.generate_pdfs_all",
            target_type="zev.Zev",
            target_id=str(zev_id),
            target_display=str(zev_id),
            summary=f"Bulk PDF generation failed: ZEV {zev_id} not found.",
            status=AuditEventStatus.FAILED,
            source=AuditEventSource.CELERY,
        )
        return

    invoices = Invoice.objects.filter(
        zev=zev,
        period_start=period_start,
        period_end=period_end,
    ).select_related("participant__party", "zev")

    try:
        failed = _render_pdfs(invoices)
    except BaseException as exc:
        # Some PDFs may already be saved — record the abort, then re-raise.
        logger.exception(Event.PDF_FAILED, extra={"zev_id": zev.pk})
        _record_aborted_batch_event(
            action_type="invoice.generate_pdfs_all",
            zev=zev,
            period_start=period_start,
            period_end=period_end,
            summary=f"Bulk PDF generation for ZEV {zev.name} aborted: {exc}.",
        )
        raise

    count = len(invoices) - failed

    logger.info(Event.PDFS_GENERATED, extra={"zev_id": zev.pk, "generated": count, "failed": failed})
    record_audit_event(
        action_category=AuditActionCategory.INVOICE,
        action_type="invoice.generate_pdfs_all",
        target_type="zev.Zev",
        target=zev,
        target_id=str(zev.id),
        target_display=zev.name,
        summary=f"Generated {count} invoice PDFs in batch.",
        status=AuditEventStatus.SUCCESS if failed == 0 else AuditEventStatus.FAILED,
        source=AuditEventSource.CELERY,
        metadata={
            "period_start": period_start,
            "period_end": period_end,
            "generated": count,
            "failed": failed,
        },
    )


@shared_task
def sweep_interrupted_invoice_jobs() -> dict:
    """Settle invoice jobs whose worker was killed (see :mod:`invoices.job_recovery`)."""
    return job_recovery.sweep()
