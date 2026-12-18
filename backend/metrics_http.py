"""Serve private Prometheus scrapes without loading the application."""

from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, UTC
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import multiprocessing
import os
import re
import signal
import sys
from pathlib import Path

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest, multiprocess

APPLICATION_PORTS = {8000, 8080}
SCRAPE_TIMEOUT = 8  # Leave room for HTTP under Prometheus's default 10s timeout.


class MetricsError(ValueError):
    pass


def _reader_event(ready):
    # No Django settings or request data in the standalone reader.
    level = "INFO" if ready else "ERROR"
    minimum = os.getenv("LOG_LEVEL", "INFO").upper()
    if minimum == "CRITICAL" or (ready and minimum in {"WARNING", "ERROR"}):
        return
    message = "Metrics server ready" if ready else "Metrics request failed"
    timestamp = datetime.now(UTC).isoformat(timespec="milliseconds")
    output = os.getenv("LOG_FORMAT", "plain" if enabled("DEBUG") else "json")
    if output.lower() == "plain":
        print(timestamp, level, "metrics_http", message, file=sys.stderr)
    else:
        print(json.dumps({
            "@timestamp": timestamp, "ecs": {"version": "9.6.0"}, "service": {"name": "openzev"},
            "log": {"level": level, "logger": "metrics_http"}, "message": message,
            "event": {"kind": "event", "action": "metrics-ready" if ready else "metrics-failed"},
        }), file=sys.stderr)


def enabled(name):
    return os.getenv(name, "").lower() in {"1", "true", "yes", "on"}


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
            self.server.report(False)
            self.send_error(503)
            return

        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


class MetricsServer(HTTPServer):
    """Run one scrape at a time."""

    def __init__(self, address, path, collect, initializer=None, report=_reader_event):
        self.report = report
        self.collect = collect
        self.initializer = initializer
        self.metrics_path = path
        self.collector = None
        super().__init__(address, MetricsHandler)

    def scrape(self):
        # The standalone reader only merges local files on a bounded tmpfs.
        if self.initializer is None:
            return self.collect()

        # A thread timeout leaves a stuck database driver running. Reuse one
        # isolated process and discard it on failure before the next scrape.
        if self.collector is None:
            self.collector = ProcessPoolExecutor(
                max_workers=1, mp_context=multiprocessing.get_context("spawn"), initializer=self.initializer,
            )
        try:
            return self.collector.submit(self.collect).result(timeout=SCRAPE_TIMEOUT)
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
        self.report(False)


def serve(enabled, port, path, collect, initializer=None, report=_reader_event):
    if not enabled:
        raise MetricsError("Metrics are disabled. Set METRICS_ENABLED=true to start the exporter.")
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise MetricsError("METRICS_PORT must be an integer.") from None
    if not 1024 <= port <= 65535 or port in APPLICATION_PORTS:
        raise MetricsError("METRICS_PORT must be 1024–65535 and distinct from the application ports.")
    if not re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", path):
        raise MetricsError("METRICS_PATH must be an absolute path with simple non-empty segments.")

    try:
        server = MetricsServer(("0.0.0.0", port), path, collect, initializer, report)
    except OSError:
        raise MetricsError("Cannot bind the metrics listener. Check METRICS_PORT.") from None

    def stop(signum, frame):
        raise SystemExit(0)

    with server:
        previous = signal.signal(signal.SIGTERM, stop)
        try:
            server.report(True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            signal.signal(signal.SIGTERM, previous)


def writer_active():
    # A read-only reader can check the lifetime lock even after a writer crash.
    import fcntl

    try:
        with (Path(os.environ["PROMETHEUS_MULTIPROC_DIR"]) / ".active").open("rb") as active:
            try:
                fcntl.flock(active, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
    except (KeyError, OSError):
        pass
    return False


def workload_registry():
    if not writer_active():
        raise MetricsError("Workload metrics unavailable")
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    return registry


def _workloads():
    return generate_latest(workload_registry())


if __name__ == "__main__":
    if os.getenv("LOG_LEVEL", "INFO").upper() not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise SystemExit("Invalid LOG_LEVEL")
    if os.getenv("LOG_FORMAT", "json").lower() not in {"json", "plain"}:
        raise SystemExit("Invalid LOG_FORMAT")
    try:
        serve(
            enabled("METRICS_ENABLED"), os.getenv("METRICS_PORT", "9100"),
            os.getenv("METRICS_PATH", "/metrics"), _workloads,
        )
    except MetricsError as exc:
        raise SystemExit(str(exc)) from None
