"""Celery tasks for account maintenance and account notifications."""

import logging
import smtplib

from celery import shared_task
from django.utils import timezone

from config.logging import Event
from .models import OAuthExchangeCode, OAuthState, User


@shared_task
def cleanup_expired_oauth_tokens() -> dict[str, int]:
    """Delete expired OAuth states and exchange codes."""
    now = timezone.now()

    deleted_states, _ = OAuthState.objects.filter(created_at__lt=now - OAuthState.TTL).delete()
    deleted_codes, _ = OAuthExchangeCode.objects.filter(created_at__lt=now - OAuthExchangeCode.TTL).delete()

    return {
        "deleted_states": deleted_states,
        "deleted_codes": deleted_codes,
    }


@shared_task(
    autoretry_for=(OSError, smtplib.SMTPException),
    retry_backoff=30,
    retry_kwargs={"max_retries": 3},
)
def send_security_notification(user_id: int, event: str, context: dict) -> None:
    """Email one security notice. Looked up by id at send time, so an account
    deleted, deactivated or left without an address in the meantime gets nothing."""
    from . import notifications

    user = User.objects.filter(pk=user_id, is_active=True).exclude(email="").first()
    if user is None:
        return
    notifications.send(
        user,
        event,
        detail=context.get("detail", ""),
        when=context.get("when"),
        ip=context.get("ip"),
        language=context.get("language", "en"),
    )


class AccountLinkError(Exception):
    """Safe for Celery events, failure monitoring and task results."""


@shared_task(ignore_result=True, max_retries=0, acks_late=False, time_limit=120)
def deliver_account_link(job_id: str) -> None:
    """One attempt. A lost SMTP acknowledgement must never trigger an automatic resend."""
    from . import link_mail

    try:
        return link_mail.deliver(job_id)
    except link_mail.RecordingError as exc:
        logging.getLogger(__name__).error(Event.LINK_RECORD_FAILED, extra={"exception_class": exc.exception_class})
    except Exception as exc:
        logging.getLogger(__name__).error(Event.LINK_DELIVERY_FAILED, extra={"exception_class": type(exc)})
    # Do not let Celery serialize the original exception, including its context.
    raise AccountLinkError("Account link processing failed")
