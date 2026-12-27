"""Last resort for one confirmed, irrecoverable document or onboarding link."""

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts import stored_credentials
from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event
from invoices.models import InvoiceAccessToken
from zev.models import ParticipantOnboardingToken

LINKS = {"invoice": InvoiceAccessToken, "onboarding": ParticipantOnboardingToken}


class Command(BaseCommand):
    help = "Permanently revoke one unreadable link after confirmed key loss."

    def add_arguments(self, parser):
        parser.add_argument("kind", choices=LINKS)
        parser.add_argument("link_id", type=UUID)
        parser.add_argument("--confirm-key-loss", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if not options["confirm_key_loss"]:
            raise CommandError("This permanently retires a link. Recover the original key or pass --confirm-key-loss.")
        try:
            stored_credentials.keyring()
        except stored_credentials.CredentialError as exc:
            raise CommandError(str(exc)) from None
        model = LINKS[options["kind"]]
        row = model.objects.select_for_update().filter(pk=options["link_id"]).first()
        if row is None:
            raise CommandError("Link not found.")
        try:
            stored_credentials.check_readable(row)
        except stored_credentials.CredentialError:
            pass
        else:
            raise CommandError("This link is readable. Nothing was changed.")

        # Keep the prefix reserved and any previous revocation date. Seal an
        # empty, unusable value so all archives must still authenticate this row.
        row.revoked_at = row.revoked_at or timezone.now()
        row.secret = ""
        row.save(update_fields=["revoked_at", "secret_encrypted"])
        parent = stored_credentials.LINK_MODELS[model._meta.label]
        record_audit_event(
            action_category=AuditActionCategory.AUTH,
            action_type="auth.unreadable_link_retired",
            zev=row.invoice.zev if model is InvoiceAccessToken else row.participant.zev,
            target_type=model._meta.label,
            target_id=str(row.pk),
            metadata={parent: str(getattr(row, parent))},
            summary="Permanently retired one unreadable link after key loss.",
            source=AuditEventSource.MANAGEMENT_COMMAND,
        )
        return self.style.SUCCESS("Retired one unreadable link.")
