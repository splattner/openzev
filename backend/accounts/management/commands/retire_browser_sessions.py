"""Maintenance operation before rolling back to a stateless JWT reader."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F

from accounts.models import BrowserSession, OAuthExchangeCode, OAuthState, User
from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event


class Command(BaseCommand):
    help = "With traffic drained, invalidate every browser session and pending OAuth flow."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError("Drain traffic first, then supply --confirm to sign out all users.")
        accounts = User.objects.update(session_version=F("session_version") + 1)
        BrowserSession.objects.all().delete()
        OAuthExchangeCode.objects.all().delete()
        OAuthState.objects.all().delete()
        record_audit_event(
            action_category=AuditActionCategory.AUTH,
            action_type="auth.sessions.retired",
            target_type="accounts.User",
            summary="Operator retired all browser sessions and pending OAuth flows.",
            source=AuditEventSource.MANAGEMENT_COMMAND,
        )
        self.stdout.write(self.style.SUCCESS(f"Retired browser sessions for {accounts} accounts."))
