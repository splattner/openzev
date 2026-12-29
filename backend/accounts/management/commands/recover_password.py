"""Set an independent password and retire existing sessions after operator verification."""

from getpass import getpass

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from accounts.passwords import recover_password, validate_recovery_target
from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event


class Command(BaseCommand):
    help = "Recover an account with an independent password and sign out existing sessions."
    independent = True

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        try:
            user = User.objects.get(username=options["username"])
        except User.DoesNotExist:
            raise CommandError("Unknown username.") from None
        # Avoid prompting for an unusable replacement. Recheck under lock on save.
        try:
            validate_recovery_target(user, independent=self.independent)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        password = getpass(f"New password for {user.username}: ")
        if not password or password != getpass("New password (again): "):
            raise CommandError("Passwords must be nonempty and match.")
        with transaction.atomic():
            try:
                user = recover_password(user, password, independent=self.independent)
            except ValidationError as exc:
                raise CommandError(" ".join(exc.messages)) from exc
            record_audit_event(
                action_category=AuditActionCategory.AUTH,
                action_type="auth.password.recovered" if self.independent else "password.change",
                target_type="accounts.User", target=user, target_id=str(user.pk),
                summary=("Operator set an independent password and revoked sessions." if self.independent
                         else "Operator changed the password and revoked sessions."),
                source=AuditEventSource.MANAGEMENT_COMMAND,
            )
        self.stdout.write(self.style.SUCCESS("Password updated; existing sessions revoked."))
