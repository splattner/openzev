"""Serve private instance metrics."""

import logging

import django
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, connections, reset_queries
from prometheus_client import generate_latest

from config.logging import Event
from metrics_http import MetricsError, serve

logger = logging.getLogger(__name__)


def _report(ready):
    if ready:
        logger.info(Event.METRICS_READY)
    else:
        logger.exception(Event.METRICS_FAILED)


def _init_collector():
    django.setup()
    # Only the dedicated collector opens connections with these defaults.
    options = connection.settings_dict["OPTIONS"]
    if connection.vendor == "postgresql":
        options.setdefault("connect_timeout", 2)
        options["options"] = f"-c statement_timeout=3000 {options.get('options', '')}".strip()
    elif connection.vendor == "sqlite":
        options.setdefault("timeout", 2)


def _collect():
    from config.metrics import metrics_registry

    reset_queries()
    try:
        return generate_latest(metrics_registry())
    finally:
        connections.close_all()


class Command(BaseCommand):
    help = "Serve metrics when METRICS_ENABLED=true."
    # No URLconf, SMTP or WebAuthn settings needed for a standalone exporter.
    requires_system_checks = []

    def handle(self, *args, **options):
        try:
            serve(settings.METRICS_ENABLED, settings.METRICS_PORT, settings.METRICS_PATH, _collect, _init_collector, _report)
        except MetricsError as exc:
            raise CommandError(str(exc)) from None
