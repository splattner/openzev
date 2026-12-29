"""Print only the local installation statistics preview."""

import json

from django.core.management.base import BaseCommand

from accounts.installation_statistics import installation_statistics_preview


class Command(BaseCommand):
    help = "Print a local preview with sample IDs without sending statistics."
    requires_system_checks = []

    def handle(self, *args, **options):
        return json.dumps(installation_statistics_preview(), indent=2)
