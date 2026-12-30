import json

from django.core.management.base import BaseCommand

from accounts.installation_statistics import installation_statistics_preview
from installation_reporting import configuration, delivery
from installation_reporting.models import ReportingState


class Command(BaseCommand):
    help = "Run one installation reporting tick. Schedule it hourly where Celery beat is not running."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Print the report that would be sent. No network access and no writes.",
        )

    def handle(self, *args, **options):
        if not options["dry_run"]:
            delivery.tick()
            return
        row = ReportingState.objects.filter(pk=1).first() or ReportingState()
        if row.pending_report:
            body = row.pending_report
        elif row.installation_id:
            body = delivery.build_report(row.installation_id)
        else:
            body = installation_statistics_preview()
        self.stderr.write(f"state: {row.state}", lambda text: text)
        self.stderr.write(f"blockers: {', '.join(configuration.blockers(row)) or 'none'}", lambda text: text)
        self.stdout.write(json.dumps(body, indent=2))
