"""Apply the configured privacy retention windows (privacy retention sweep spec).

Zero disables the corresponding step. Repeat runs skip already scrubbed rows.

* Remove IP addresses and user agents from old audit events, preserving
  the action, actor, target and timestamp.
* Clear email recipients and SMTP errors, which can repeat the address.
  Keep the log row because the latest delivery status drives invoice readiness.
* Clear the payer's name and text on payments from bank files. Date, amount and
  reference stay with the accounting records.
* Expire read notifications from the time they were read and unread ones
  from arrival, using separate windows.
* Delete verification, magic-link and onboarding tokens only after they
  have been unusable for ``PRIVACY_TOKEN_GRACE_DAYS``.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from accounts.models import MAGIC_LINK_LIFETIME, EmailVerificationToken, MagicLinkToken
from audit.models import AuditActionCategory, AuditEvent, AuditEventSource
from audit.services import record_audit_event
from invoices.models import BankTransaction, EmailLog
from notifications.models import Notification
from zev.models import ParticipantOnboardingToken

ACTION_SWEPT = "privacy.swept"

STEPS = ("audit_network", "email_log", "bank_payers", "notifications", "tokens")


def _days(name: str) -> int:
    return max(int(getattr(settings, name, 0) or 0), 0)


def _audit_network(now, dry_run: bool) -> int:
    days = _days("PRIVACY_AUDIT_NETWORK_RETENTION_DAYS")
    if not days:
        return 0
    rows = AuditEvent.objects.filter(created_at__lt=now - timedelta(days=days)).exclude(
        ip_address__isnull=True, user_agent=""
    )
    if dry_run:
        return rows.count()
    return rows.update(ip_address=None, user_agent="")


def _email_log(now, dry_run: bool) -> int:
    days = _days("PRIVACY_EMAIL_LOG_RETENTION_DAYS")
    if not days:
        return 0
    rows = EmailLog.objects.filter(created_at__lt=now - timedelta(days=days)).exclude(
        recipient="", error_message=""
    )
    if dry_run:
        return rows.count()
    return rows.update(recipient="", error_message="")


def _bank_payers(now, dry_run: bool) -> int:
    days = _days("PRIVACY_BANK_PAYER_RETENTION_DAYS")
    if not days:
        return 0
    rows = BankTransaction.objects.filter(created_at__lt=now - timedelta(days=days)).exclude(
        debtor_name="", remittance=""
    )
    return rows.count() if dry_run else rows.update(debtor_name="", remittance="")


def _notifications(now, dry_run: bool) -> int:
    """Delete read notifications after the read window and unread ones after the unread window."""
    expired = Q(pk__in=[])
    read_days = _days("PRIVACY_NOTIFICATION_READ_RETENTION_DAYS")
    if read_days:
        expired |= Q(read_at__lt=now - timedelta(days=read_days))
    unread_days = _days("PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS")
    if unread_days:
        expired |= Q(read_at__isnull=True, created_at__lt=now - timedelta(days=unread_days))
    if not (read_days or unread_days):
        return 0
    rows = Notification.objects.filter(expired)
    if dry_run:
        return rows.count()
    return rows.delete()[0]


def _spent_tokens(now, dry_run: bool) -> dict[str, int]:
    """Delete tokens that have been unusable for longer than the grace window."""
    days = _days("PRIVACY_TOKEN_GRACE_DAYS")
    if not days:
        return {}
    cutoff = now - timedelta(days=days)

    verification = Q(consumed_at__lt=cutoff)
    for purpose, lifetime in EmailVerificationToken.LIFETIMES.items():
        verification |= Q(purpose=purpose, created_at__lt=cutoff - lifetime)

    querysets = {
        "email_verification": EmailVerificationToken.objects.filter(verification),
        "magic_link": MagicLinkToken.objects.filter(
            Q(consumed_at__lt=cutoff) | Q(created_at__lt=cutoff - MAGIC_LINK_LIFETIME)
        ),
        "onboarding": ParticipantOnboardingToken.objects.filter(
            Q(revoked_at__lt=cutoff) | Q(expires_at__lt=cutoff)
        ),
    }
    if dry_run:
        return {name: qs.count() for name, qs in querysets.items()}
    return {name: qs.delete()[0] for name, qs in querysets.items()}


def sweep(*, dry_run: bool = False, source: str = AuditEventSource.CELERY) -> dict:
    """Apply every enabled retention window.

    Returns the per-step counts. Outside a dry run, a sweep that changed
    something leaves one ``privacy.swept`` audit event with those counts, so
    the scrubbing itself is traceable; an idle sweep leaves nothing.
    """
    now = timezone.now()
    tokens = _spent_tokens(now, dry_run)
    report = {
        "dry_run": dry_run,
        "audit_network": _audit_network(now, dry_run),
        "email_log": _email_log(now, dry_run),
        "bank_payers": _bank_payers(now, dry_run),
        "notifications": _notifications(now, dry_run),
        "tokens": tokens,
    }
    report["total"] = sum(report[step] for step in STEPS if step != "tokens") + sum(tokens.values())

    if report["total"] and not dry_run:
        record_audit_event(
            action_category=AuditActionCategory.SYSTEM,
            action_type=ACTION_SWEPT,
            target_type="privacy.RetentionSweep",
            target_display="Privacy retention sweep",
            summary=f"Privacy sweep scrubbed or deleted {report['total']} record(s).",
            source=source,
            metadata={key: report[key] for key in STEPS},
        )
    return report
