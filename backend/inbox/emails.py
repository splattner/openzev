"""The optional email for a delivered document (SPEC-2026-11-participant-document-inbox §6.5).

Link-only and without an attachment: the document lives in the inbox, the
email says it is there. An invoice is never emailed from here (its own email
carries the PDF), and the participant's address is never written to the audit
trail.
"""

from __future__ import annotations

import logging
from collections import deque
from time import monotonic

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from kombu.exceptions import OperationalError as BrokerError

from audit.models import AuditEventSource, AuditEventStatus
from config.logging import Event
from config.safe_format import render_with_fallback

from .links import inbox_url
from .models import DocumentKind
from .services import _audit

logger = logging.getLogger(__name__)


class DocumentEmailNotSent(RuntimeError):
    """The mail backend accepted no message, so the audit names the cause, not just ``RuntimeError``."""


class DocumentEmailUnconfirmed(RuntimeError):
    """A nonstandard backend result cannot prove that a retry is safe."""


class DocumentEmailQueueSkipped(RuntimeError):
    """Publication stopped before this recipient was attempted."""


def queue_document_emails(documents) -> tuple[int, int, list[str], list[str]]:
    """Queue emails after commit. Return queued and missing-address counts,
    then document IDs with uncertain publication and IDs never attempted.
    """
    from .tasks import send_document_email_task

    pending = deque()
    without_email = 0
    for document in documents:
        if document.participant is None or document.kind == DocumentKind.INVOICE:
            continue
        if document.participant.email:
            pending.append(document)
        else:
            without_email += 1

    scheduled = len(pending)
    unconfirmed, skipped = [], []

    def publish():
        # Bound connection retries as well as publication. Do not wait on
        # the result backend or inherit a long-lived pooled connection.
        deadline = monotonic() + 5
        try:
            with send_document_email_task.app.connection_for_write(
                connect_timeout=1,
                transport_options={
                    "max_retries": 0, "socket_connect_timeout": 1, "socket_timeout": 1, "retry_on_timeout": False,
                },
            ) as connection:
                while pending and monotonic() < deadline:
                    document = pending.popleft()
                    try:
                        send_document_email_task.apply_async(
                            args=(str(document.pk),), connection=connection, retry=False, ignore_result=True,
                        )
                    except Exception as exc:
                        unconfirmed.append(str(document.pk))
                        logger.error(Event.DOCUMENT_EMAIL_QUEUE_UNCONFIRMED, extra={
                            "document_id": document.pk, "exception_class": type(exc),
                        })
                        record_email_failure(document, exc, queue=True)
                        if isinstance(exc, BrokerError):
                            break
        except Exception as exc:
            logger.error(Event.DOCUMENT_EMAIL_BROKER_FAILED, extra={"exception_class": type(exc)})

        if pending:
            logger.error(Event.DOCUMENT_EMAIL_QUEUE_SKIPPED, extra={"omitted": len(pending)})
            for document in pending:
                skipped.append(str(document.pk))
                record_email_failure(document, DocumentEmailQueueSkipped(), queue=True)

    if scheduled:
        transaction.on_commit(publish)
    # Delivery views call this outside their write transaction. When deferred,
    # return a snapshot of scheduled work, never a list that mutates later.
    return scheduled - len(unconfirmed) - len(skipped), without_email, unconfirmed.copy(), skipped.copy()


def render_document_email(document) -> tuple[str, str]:
    """Subject and body: the ZEV language's default, or the admin's override for every language."""
    from invoices.email_context import build_document_email_context
    from invoices.models import DOCUMENT_EMAIL_DEFAULTS_BY_LANGUAGE, EmailTemplate

    zev = document.zev
    defaults = DOCUMENT_EMAIL_DEFAULTS_BY_LANGUAGE.get(
        zev.invoice_language or "de", DOCUMENT_EMAIL_DEFAULTS_BY_LANGUAGE["en"]
    )
    override = EmailTemplate.objects.filter(template_key="document_delivered").first()
    context = build_document_email_context(
        participant_name=document.participant.full_name,
        zev_name=zev.name,
        title=document.title,
        inbox_url=inbox_url(document.participant) or f"{settings.FRONTEND_URL.rstrip('/')}/me/documents",
    )

    def render(template: str, fallback: str) -> str:
        return render_with_fallback(
            template, fallback, context,
            on_error=lambda exc: logger.warning(Event.DOCUMENT_EMAIL_TEMPLATE_FALLBACK, extra={
                "document_id": document.pk, "exception_class": type(exc),
            }),
        )

    return (
        render(override.subject if override else defaults["subject"], defaults["subject"]),
        render(override.body if override else defaults["body"], defaults["body"]),
    )


def send_document_email(document) -> bool:
    """Send the email and attempt to audit it. Return False if skipped and raise on send failure."""
    participant = document.participant
    if participant is None or not participant.email or not document.is_current:
        return False
    subject, body = render_document_email(document)
    sent = EmailMessage(
        subject=subject, body=body, from_email=settings.DEFAULT_FROM_EMAIL, to=[participant.email]
    ).send(fail_silently=False)
    if type(sent) is not int or sent not in (0, 1):
        raise DocumentEmailUnconfirmed("The mail backend did not confirm delivery.")
    if sent == 0:
        raise DocumentEmailNotSent("The mail backend did not send the document email.")

    # Retrying after a successful send would send the email again.
    try:
        _audit(
            "emailed", document, source=AuditEventSource.CELERY,
            summary=f"Emailed the participant that “{document.title}” was delivered.",
        )
    except Exception as exc:
        logger.error(Event.DOCUMENT_EMAIL_SENT_AUDIT_FAILED, extra={
            "document_id": document.pk, "exception_class": type(exc),
        })
    return True


def record_email_failure(document, exc: Exception, *, queue=False) -> None:
    """Audit a queue or send failure. Only the error class is kept: its text may quote the address."""
    if isinstance(exc, DocumentEmailQueueSkipped):
        summary = f"Skipped queueing email for “{document.title}”."
    elif queue:
        summary = f"Could not confirm email queueing for “{document.title}”."
    else:
        summary = f"Emailing the participant about “{document.title}” failed."
    try:
        _audit(
            "emailed", document, source=AuditEventSource.API if queue else AuditEventSource.CELERY,
            user=document.delivered_by if queue else None,
            summary=summary,
            status=AuditEventStatus.FAILED,
            metadata={"error": type(exc).__name__, **({"stage": "queue"} if queue else {})},
        )
    except Exception as audit_exc:
        logger.error(Event.DOCUMENT_EMAIL_AUDIT_FAILED, extra={
            "document_id": document.pk, "exception_class": type(audit_exc),
        })
