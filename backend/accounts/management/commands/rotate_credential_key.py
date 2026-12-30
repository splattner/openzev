"""Re-encrypt OAuth clients and reusable links without issuing new credentials."""

from django.core.checks import Tags
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts import credential_v1, stored_credentials
from accounts.models import OAuthProvider
from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event
from installation_reporting.models import ReportingState
from invoices.models import InvoiceAccessToken
from zev.models import ParticipantOnboardingToken


def _rotate(rows, field, ring):
    # Keep locks through the audit write, but materialize only one page at a time.
    locked = rows.select_for_update()
    page = locked
    count = 0
    while batch := list(page[:500]):
        for row in batch:
            value = credential_v1.decrypt(row, getattr(row, field), ring)
            setattr(row, field, credential_v1.encrypt(row, value, ring))
        rows.bulk_update(batch, [field])
        count += len(batch)
        page = locked.filter(pk__gt=batch[-1].pk)
    return count


class Command(BaseCommand):
    help = "Rotate provider, link and installation reporting secrets onto the first key in CREDENTIAL_ENCRYPTION_KEYS."
    # The worker has no browser origins. Validate its keyring explicitly below.
    requires_system_checks = [Tags.models]

    def add_arguments(self, parser):
        parser.add_argument(
            "--check-only", action="store_true",
            help="Verify key configuration and read every credential without rewriting any rows.",
        )

    def _check(self, rows, field, ring):
        total = unreadable = 0
        label = rows.model._meta.label
        parent = credential_v1.LINK_MODELS.get(label)
        for row in rows.iterator(chunk_size=500):
            total += 1
            try:
                credential_v1.decrypt(row, getattr(row, field), ring)
            except credential_v1.CredentialError:
                detail = f" ({parent}={getattr(row, parent)})" if parent else ""
                self.stderr.write(f"Unreadable: {label} {row.pk}{detail}")
                unreadable += 1
        return total, unreadable

    @transaction.atomic
    def handle(self, *args, **options):
        check_only = options["check_only"]
        counts = {}
        unreadable = 0
        try:
            ring = credential_v1.keyring()
            for model, field in (
                (OAuthProvider, "client_secret_encrypted"),
                (ParticipantOnboardingToken, "secret_encrypted"),
                (InvoiceAccessToken, "secret_encrypted"),
                (ReportingState, "secret_ciphertext"),
            ):
                rows = model.objects.order_by("pk")
                if model is OAuthProvider:
                    rows = rows.exclude(client_secret_encrypted="")
                elif model is ReportingState:
                    rows = rows.exclude(secret_ciphertext="")
                if check_only:
                    count, failures = self._check(rows, field, ring)
                    unreadable += failures
                else:
                    count = _rotate(rows, field, ring)
                counts[model._meta.model_name] = count
        except credential_v1.CredentialError as exc:
            raise CommandError(str(exc) if check_only else f"{exc} No credentials were changed.") from None

        total = sum(counts.values())
        if check_only:
            if unreadable:
                stored_credentials.log_unreadable()
                raise CommandError(f"{unreadable} of {total} credential(s) unreadable. Check CREDENTIAL_ENCRYPTION_KEYS.")
            return self.style.SUCCESS(f"Verified {total} credential(s).")
        record_audit_event(
            action_category=AuditActionCategory.AUTH,
            action_type="auth.credential_key_rotated",
            target_type="accounts.CredentialKeyring",
            summary=f"Re-encrypted {total} provider and link credential(s).",
            source=AuditEventSource.MANAGEMENT_COMMAND,
            metadata=counts,
        )
        return self.style.SUCCESS(f"Re-encrypted {total} credential(s).")
