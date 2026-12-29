"""The life of one ``EmailLog`` row, from the queue to SMTP (ADR 0004, ADR 0059).

The row exists before its job is queued. Sending needs a claim, and only one
job can get it, so a job that Valkey delivers twice, that a newer send
replaced, or that the sweep gave up sends nothing.

Decisions that depend on the newest attempt are made under the invoice lock.
"""
from smtplib import SMTPNotSupportedError, SMTPRecipientsRefused

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from .job_recovery import queued_deadline, running_deadline
from .models import EmailLog, Invoice, InvoiceStatus


class InvoiceEmailNotSent(RuntimeError):
    """The mail backend explicitly reported that it sent zero messages."""


class EmailInProgress(APIException):
    """The mail server may be accepting the previous attempt right now."""

    status_code = 409
    default_code = "email_in_progress"
    default_detail = {
        "code": default_code,
        "detail": "An email for this invoice is being sent. Wait until its result is known.",
    }


class EmailAttemptOutdated(APIException):
    """The attempt to retry is no longer the newest one."""

    status_code = 409
    default_code = "email_attempt_outdated"
    default_detail = {
        "code": default_code,
        "detail": "This invoice has been emailed again since. Check the newest email.",
    }


def _unclaimed(**lookup):
    # A null deadline is a row from before claims existed: its worker may be sending.
    return EmailLog.objects.filter(
        status=EmailLog.Status.PENDING, send_started_at__isnull=True, pending_until__isnull=False, **lookup,
    )


def _lock(invoice) -> Invoice:
    return Invoice.objects.select_for_update(of=("self",)).get(pk=invoice.pk)


def _newest(invoice) -> EmailLog | None:
    return EmailLog.newest_first(invoice.pk).first()


def _may_have_arrived(invoice, attempt) -> bool:
    """Whether the participant may already have this approved invoice from ``attempt``."""
    if attempt is None:
        return False
    if attempt.status == EmailLog.Status.PENDING:
        return attempt.send_started_at is not None or attempt.pending_until is None
    if attempt.status == EmailLog.Status.SENT:
        # An email from before the approval carried the draft.
        return not (invoice.approved_at and attempt.sent_at and attempt.sent_at < invoice.approved_at)
    return attempt.status == EmailLog.Status.UNKNOWN


def _create(invoice, recipient) -> EmailLog:
    return EmailLog.objects.create(
        invoice=invoice, recipient=recipient, subject=invoice.invoice_number, pending_until=queued_deadline(),
    )


def _clear_pending(invoice) -> bool:
    """Withdraw queued attempts. False if an attempt may already be at the mail server."""
    _unclaimed(invoice=invoice).update(status=EmailLog.Status.FAILED, error_code=EmailLog.ErrorCode.REPLACED)
    return not EmailLog.objects.filter(invoice=invoice, status=EmailLog.Status.PENDING).exists()


def replace(invoice, recipient) -> EmailLog:
    """Record a new attempt in place of any that is still waiting.

    Raises ``EmailInProgress`` while an earlier one is at the mail server.
    """
    with transaction.atomic():
        # Two people sending at once: the second replaces the first.
        _lock(invoice)
        if not _clear_pending(invoice):
            raise EmailInProgress
        return _create(invoice, recipient)


def replace_unless_delivered(invoice, recipient) -> EmailLog | None:
    """``replace`` for a batch, which never sends an invoice that may have arrived.

    The batch read its invoices before it started queueing, so this looks again.
    """
    with transaction.atomic():
        locked = _lock(invoice)
        if locked.status != InvoiceStatus.APPROVED or not _clear_pending(locked):
            return None
        # Read the outcome after competing with claim(): a worker that won
        # may already have changed the attempt from pending to sent or unknown.
        if _may_have_arrived(locked, _newest(locked)):
            return None
        return _create(locked, recipient)


def replace_failed(log) -> EmailLog:
    """``replace`` for a retry, which is only right while ``log`` is the newest attempt."""
    with transaction.atomic():
        _lock(log.invoice)
        newest = _newest(log.invoice)
        if newest is None or newest.pk != log.pk or newest.status != EmailLog.Status.FAILED:
            raise EmailAttemptOutdated
        return replace(log.invoice, log.recipient)


def adopt(invoice, recipient) -> EmailLog | None:
    """The attempt of a job that an older version queued without recording one.

    None when an attempt recorded since then covers it.
    """
    with transaction.atomic():
        locked = _lock(invoice)
        newest = _newest(locked)
        if newest and (newest.status in (EmailLog.Status.PENDING, EmailLog.Status.UNKNOWN) or (
            locked.status == InvoiceStatus.APPROVED and _may_have_arrived(locked, newest)
        )):
            return None
        return _create(invoice, recipient)


def start(log_id) -> bool:
    """A worker picked the job up. False when the attempt is no longer open."""
    return bool(_unclaimed(pk=log_id).update(pending_until=running_deadline()))


def requeue(log_id) -> None:
    """The job goes back to the queue before it sent anything."""
    _unclaimed(pk=log_id).update(pending_until=queued_deadline())


def claim(log_id, *, invoice, subject) -> bool:
    """Serialize the handoff with cancellation, then release both locks before SMTP."""
    with transaction.atomic():
        locked = _lock(invoice)
        attempt = _unclaimed(pk=log_id, invoice_id=locked.pk)
        if locked.status == InvoiceStatus.CANCELLED:
            attempt.update(status=EmailLog.Status.FAILED, error_code=EmailLog.ErrorCode.CANCELLED)
            return False
        return bool(attempt.update(
            send_started_at=timezone.now(), pending_until=running_deadline(), subject=subject,
        ))


def was_refused(exc) -> bool:
    """Whether an error after the claim proves that the message was not accepted.

    It does if the server said so, or if the message was never handed over. Any
    other error, a lost connection above all, can hide that the server took it
    (RFC 5321 section 4.5.3.2.6).
    """
    return (
        isinstance(exc, (InvoiceEmailNotSent, SMTPRecipientsRefused, SMTPNotSupportedError, ValueError))
        or getattr(exc, "smtp_code", 0) >= 400
    )


def fail_sending(log, message, *, claimed, retry, error_code="") -> tuple[bool, EmailLog | None]:
    """The message was not accepted. Returns whether the attempt was still
    open, and the attempt for the automatic retry if there is one.

    A job that never got the claim must not close an attempt that another copy
    of it is sending. Both rows are written at once: a manual send in between
    would otherwise add to the retry instead of replacing it, and the
    participant would get two emails.
    """
    with transaction.atomic():
        locked = _lock(log.invoice)
        still_open = bool(EmailLog.objects.filter(
            pk=log.pk, status=EmailLog.Status.PENDING, send_started_at__isnull=not claimed,
        ).update(status=EmailLog.Status.FAILED, error_message=message, error_code=error_code))
        if still_open and retry and locked.status != InvoiceStatus.CANCELLED:
            return True, _create(locked, log.recipient)
        return still_open, None


def lose_track(log_id, message, *, error_code="") -> None:
    """The message may have been accepted. A person has to decide what happens next."""
    EmailLog.objects.filter(pk=log_id, status=EmailLog.Status.PENDING).update(
        status=EmailLog.Status.UNKNOWN, error_message=message, error_code=error_code,
    )


def fail_unsent(log_id, message, **fields) -> None:
    """Close an attempt that never reached the mail server; otherwise do nothing."""
    _unclaimed(pk=log_id).update(status=EmailLog.Status.FAILED, error_message=message, **fields)
