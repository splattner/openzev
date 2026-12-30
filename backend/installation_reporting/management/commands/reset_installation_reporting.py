from django.core.management.base import BaseCommand, CommandError

from installation_reporting import service


class Command(BaseCommand):
    help = "Forget local reporting identity and consent without contacting the collector (for clones)."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Confirm. The command refuses without it.")

    def handle(self, *args, **options):
        if not options["yes"]:
            raise CommandError("This erases the reporting identity. Run again with --yes.")
        removed = service.reset()
        self.stdout.write("Reporting state erased." if removed else "There was no reporting state.")
