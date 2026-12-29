from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from metering.settlement.offline import RosterError, check_delivery, read_roster


class Command(BaseCommand):
    help = (
        "Compare the C40 files of one LEG and period with a roster. The check counts any interval"
        " in both an original and its correction as repeated. It reads local files only, imports nothing"
        " and prints no identifiers from the files. It exits with an error if a check finds a problem."
    )
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("files", nargs="+", type=Path, help="E66 and optional E31 files, plain or gzip")
        parser.add_argument("--roster", required=True, type=Path, help="JSON file described in the LEG import spec")

    def handle(self, *, files, roster, **options):
        try:
            report = check_delivery(files, read_roster(roster.read_text(encoding="utf-8")))
        except RosterError as exc:
            raise CommandError(f"Roster refused. Check {exc}.") from None
        except (OSError, UnicodeError) as exc:
            raise CommandError(f"A file could not be read ({type(exc).__name__}).") from None
        self.stdout.write("\n".join(report.lines))
        if report.problems:
            raise CommandError(f"{report.problems.total()} problems found: {', '.join(sorted(report.problems))}.")
        self.stdout.write("No problem found by the checks above. This approves nothing.")
