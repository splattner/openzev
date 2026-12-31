"""Keep the password's origin and pending flag, and retire prior logins."""

from getpass import getuser

from django.db import DEFAULT_DB_ALIAS

from .recover_password import Command as RecoveryCommand


class Command(RecoveryCommand):
    help = "Change a password without changing its origin and sign out existing sessions."
    independent = False

    def add_arguments(self, parser):
        parser.add_argument("username", nargs="?")
        # openZEV uses one database for the account, sessions, links and audit.
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS, choices=[DEFAULT_DB_ALIAS])

    def handle(self, *args, **options):
        options["username"] = options["username"] or getuser()
        return super().handle(*args, **options)
