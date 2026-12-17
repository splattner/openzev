"""Metrics HTTP requests bypass Django."""

import logging
import multiprocessing
import re
import signal
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer

import django
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, connections, reset_queries
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from config.logging import Event

logger = logging.getLogger(__name__)
APPLICATION_PORTS = {8000, 8080}
SCRAPE_TIMEOUT = 8  # Leave room for HTTP under Prometheus's default 10s timeout.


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


class MetricsHandler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        # The default handler includes the raw request line.
        pass

    def send_error(self, code, message=None, explain=None):
        # Even an invalid HTTP method may contain secrets.
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path.partition("?")[0] != self.server.metrics_path:
            self.send_error(404)
            return

        try:
            body = self.server.scrape()
        except Exception:
            logger.exception(Event.METRICS_FAILED)
            self.send_error(503)
            return

        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


class MetricsServer(HTTPServer):
    """Serve one scrape at a time to bound concurrent queries and broker pings."""

    def __init__(self, address, path):
        self.metrics_path = path
        self.collector = None
        super().__init__(address, MetricsHandler)

    def scrape(self):
        # A thread timeout leaves a stuck database driver running. Reuse one
        # isolated process and discard it on failure before the next scrape.
        if self.collector is None:
            self.collector = ProcessPoolExecutor(
                max_workers=1, mp_context=multiprocessing.get_context("spawn"), initializer=_init_collector,
            )
        try:
            return self.collector.submit(_collect).result(timeout=SCRAPE_TIMEOUT)
        except Exception:
            self.stop_collector()
            raise

    def stop_collector(self):
        if self.collector is not None:
            self.collector.kill_workers()
            self.collector = None

    def server_close(self):
        super().server_close()
        self.stop_collector()

    def handle_error(self, request, client_address):
        # socketserver otherwise prints the peer and a raw traceback to stderr.
        logger.exception(Event.METRICS_FAILED)


class Command(BaseCommand):
    help = "Serve metrics when METRICS_ENABLED=true."
    # No URLconf, SMTP or WebAuthn settings needed for a standalone exporter.
    requires_system_checks = []

    def handle(self, *args, **options):
        if not settings.METRICS_ENABLED:
            raise CommandError("Metrics are disabled. Set METRICS_ENABLED=true to start the exporter.")
        try:
            port = int(settings.METRICS_PORT)
        except (TypeError, ValueError):
            raise CommandError("METRICS_PORT must be an integer.") from None
        if not 1024 <= port <= 65535 or port in APPLICATION_PORTS:
            raise CommandError("METRICS_PORT must be 1024–65535 and distinct from the application ports.")
        if not re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", settings.METRICS_PATH):
            raise CommandError("METRICS_PATH must be an absolute path with simple non-empty segments.")

        try:
            server = MetricsServer(("0.0.0.0", port), settings.METRICS_PATH)
        except OSError:
            raise CommandError("Cannot bind the metrics listener. Check METRICS_PORT.") from None

        def stop(signum, frame):
            raise SystemExit(0)

        with server:
            previous = signal.signal(signal.SIGTERM, stop)
            try:
                logger.info(Event.METRICS_READY)
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                signal.signal(signal.SIGTERM, previous)
