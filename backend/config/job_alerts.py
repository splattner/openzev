"""Opt-in operator mail for terminal background job failures."""

from datetime import UTC, datetime
import logging
from time import time

from celery import current_task, shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.core.validators import validate_email

from .log_context import correlation_key
from .logging import Event

logger = logging.getLogger(__name__)

COOLDOWN = 15 * 60
PUBLISH_BACKOFF = 60
SOURCE_COOLDOWN = 24 * 60 * 60
DEDUPLICATION = 24 * 60 * 60

# Fixed guidance only. Exceptions and job records can contain customer data.
_BACKUP = "Check backup history, destination access and encryption settings."
_PDF = "Review failed documents and worker logs before regenerating missing PDFs."
_TARIFF = "Check dynamic price sources and coverage before billing."
_METERING = "Check energy data source health and worker logs."
_SOURCE_ACTIONS = {
    "tariffs.tasks.fetch_dynamic_prices": _TARIFF,
    "tariffs.tasks.refresh_dynamic_tariff_sources": _TARIFF,
    "metering.tasks.sync_supplementary_source": _METERING,
    "metering.tasks.refresh_supplementary_sources": _METERING,
    "metering.tasks.poll_sdat_route": "Check the SDAT pickup error in the audit log, the account and the network path.",
}
_ACTIONS = {
    **_SOURCE_ACTIONS,
    "backups.tasks.run_backup_job": _BACKUP,
    "backups.tasks.scheduled_backup": _BACKUP,
    "backups.tasks.run_restore_job": "Review restore history and the safety backup before taking further action.",
    "backups.tasks.run_verify_job": "Check archive integrity and access before relying on this backup.",
    "backups.tasks.sweep_backup_artifacts": "Check stalled jobs and backup destination access for file cleanup.",
    "invoices.tasks.generate_zev_invoices_task": "Check the invoice audit event, saved drafts and PDFs before rerunning.",
    "invoices.tasks.generate_zev_pdfs_task": _PDF,
    "invoices.tasks.generate_invoice_pdf_task": _PDF,
    "invoices.tasks.generate_credit_pdf_task": _PDF,
    "invoices.tasks.send_invoice_email_task": "Check delivery history and SMTP logs before resending any invoice.",
    "inbox.tasks.send_document_email_task": "Check the document email audit event and mail transport.",
    "accounts.tasks.deliver_account_link": "Check account link delivery, shared cache and mail transport.",
    "accounts.tasks.send_security_notification": "Check security notice delivery and mail transport.",
    "exports.tasks.run_export_job": "Check export history and storage availability.",
    "exports.tasks.sweep_export_jobs": "Check stalled exports and storage access for expired files.",
    "metering.tasks.process_sdat_intake": "Find the SDAT receipt in the audit log and resolve its cause before retrying it.",
    "metering.tasks.consume_sdat_readings": "Check the community's SDAT inbox and the worker logs, then restart processing.",
    "notifications.tasks.check_metering_coverage": "Check worker logs and the database. The next daily check tries every community again.",
    "privacy.tasks.sweep_personal_data": "Check the retention schedule and the last completed privacy sweep.",
}


def _expected(name, exc):
    if name == "backups.tasks.run_restore_job":
        from backups.restore_zev import RestoreRefused

        return isinstance(exc, RestoreRefused)
    if name == "exports.tasks.run_export_job":
        from exports.exporters import ExportError, ExportRenderError

        return isinstance(exc, ExportError) and not isinstance(exc, ExportRenderError)
    if name == "tariffs.tasks.fetch_dynamic_prices":
        from tariffs.dynamic.storage import BilledPriceChanged

        return isinstance(exc, BilledPriceChanged)
    if name == "invoices.tasks.generate_zev_invoices_task":
        from allocation.errors import AllocationError
        from invoices.engine import DynamicTariffError, InvoiceNotReplaceableError, InvoiceParticipantUnavailable

        return isinstance(exc, (
            AllocationError, DynamicTariffError, InvoiceNotReplaceableError, InvoiceParticipantUnavailable,
        )) or _payment_error(exc)
    if name in (
        "invoices.tasks.generate_invoice_pdf_task", "invoices.tasks.generate_zev_pdfs_task",
        "invoices.tasks.send_invoice_email_task",
    ):
        return _payment_error(exc)
    return False


def _payment_error(exc):
    from invoices.workflow import InvoicePaymentError

    return isinstance(exc, InvoicePaymentError)


def mark_job_failed(exc=None, *, job=None):
    """Flag a handled failure on the current invocation."""
    if not settings.JOB_FAILURE_ALERT_EMAIL or not current_task:
        return
    try:
        target = job or current_task.name
        if current_task.name not in _ACTIONS or target not in _ACTIONS:
            return
        if exc is not None and _expected(target, exc):
            return
        # Prefer the executing job to incidental recovery, regardless of call order.
        if target == current_task.name or not getattr(current_task.request, "_failed_job", None):
            current_task.request._failed_job = target
    except Exception as error:
        logger.error(Event.ALERT_QUEUE_FAILED, extra={"exception_class": type(error)})


def _delivery_key(name, reference):
    return f"job-alert:delivery:{name}:{reference}"


def queue_job_alert(name, task_id, exc=None, *, handled=None):
    if not settings.JOB_FAILURE_ALERT_EMAIL or name not in _ACTIONS:
        return
    try:
        # On success or an expected refusal, preserve any separate recovery failure.
        if (exc is None and handled is not None) or (exc is not None and _expected(name, exc)):
            if handled not in _ACTIONS:
                return
            name = handled
        reference = correlation_key(task_id)
        if not reference or cache.get(_delivery_key(name, reference)):
            return
        # A broker error may mean the acknowledgement was lost. Limit another
        # publish briefly, and only extend to the full cooldown after success.
        key = f"job-alert:cooldown:{name}"
        if not cache.add(key, True, timeout=PUBLISH_BACKOFF):
            return
        send_job_alert.apply_async(
            args=(name, reference, int(time())), retry=False, add_to_parent=False,
        )
        cache.touch(key, timeout=SOURCE_COOLDOWN if name in _SOURCE_ACTIONS else COOLDOWN)
    except Exception as error:
        logger.error(Event.ALERT_QUEUE_FAILED, extra={"exception_class": type(error)})


class AlertDeliveryError(Exception):
    """A sanitized failure for Celery's attempt metrics and logs."""


@shared_task(ignore_result=True)
def send_job_alert(name, reference, timestamp):
    """One delivery attempt, including on redelivery after an uncertain SMTP outcome."""
    address = settings.JOB_FAILURE_ALERT_EMAIL
    if not address or name not in _ACTIONS or not reference or correlation_key(reference) != reference:
        return
    try:
        validate_email(address)
        if not cache.add(_delivery_key(name, reference), True, timeout=DEDUPLICATION):
            return
        when = datetime.fromtimestamp(timestamp, UTC).isoformat(timespec="seconds")
        window = "24 hours" if name in _SOURCE_ACTIONS else "15 minutes"
        email = EmailMessage(
            subject=f"[openZEV] Job failure in {name}",
            body=(
                f"openZEV recorded a failure in {name} at {when}.\n"
                f"Search the worker logs for task ID {reference}.\n\n"
                f"{_ACTIONS[name]}\n"
                f"Other failures of this job type may go unreported by email for {window}. "
                "Check the audit and worker logs.\n"
            ),
            to=[address],
        )
        if email.send() == 1:
            return
        logger.error(Event.ALERT_DELIVERY_FAILED)
    except Exception as error:
        logger.error(Event.ALERT_DELIVERY_FAILED, extra={"exception_class": type(error)})
    # Keep the transport exception and its context out of the task result.
    raise AlertDeliveryError("Job failure alert delivery failed")
