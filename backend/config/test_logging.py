"""Regression coverage at the deployed stream boundary, not pytest's capture formatter."""
from datetime import timedelta
from hashlib import sha256
from io import StringIO
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest import mock
from uuid import uuid4

from celery import signals
from celery.app.task import Context
from celery.app.trace import LOG_FAILURE, LOG_RETRY, LOG_SUCCESS
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase
from django.utils.functional import SimpleLazyObject
from gunicorn.config import Config

from accounts.tasks import cleanup_expired_oauth_tokens
from audit.middleware import AuditRequestContextMiddleware
from config.celery import bind_task_context, reset_task_context
from config.gunicorn import AccessLogger
from config.log_context import current_context
from config.logging import Event, SafeFormatter, SafeStreamHandler, logging_config

CANARY = "PRIVATE_REQUEST_TOKEN"


def log_line(message, *args, name="invoices.tasks", output="json", **extras):
    record = logging.LogRecord(name, logging.INFO, __file__, 1, message, args, sys.exc_info(), "send")
    record.__dict__.update(extras)
    return SafeFormatter(output).format(record)


class LoggingTests(SimpleTestCase):
    def test_settings(self):
        self.assertEqual(logging_config(debug=True)["formatters"]["safe"]["output"], "plain")
        self.assertEqual(logging_config(debug=False)["formatters"]["safe"]["output"], "json")
        config = logging_config(debug=False, level="warning", output="PLAIN")
        self.assertEqual(config["root"]["level"], "WARNING")
        self.assertEqual(config["formatters"]["safe"]["output"], "plain")
        for args in ({"output": CANARY}, {"level": CANARY}):
            with self.assertRaises(ImproperlyConfigured) as error:
                logging_config(debug=False, **args)
            self.assertNotIn(CANARY, str(error.exception))

    def test_event_fields(self):
        pk = uuid4()
        fields = {
            "invoice_id": pk, "generated": 2, "zev_id": CANARY, "user_id": 99,
            "request_id": CANARY, "task_id": CANARY, "password": CANARY, "error_code": CANARY,
            "exception_class": CANARY, "document_id": CANARY,
            "iban": "CH123456789", "headers": {"Authorization": CANARY},
            "metadata": [{"ToKeN": CANARY}], "extra": object(), "failed": True,
            "@timestamp": CANARY, "ecs": {"version": CANARY}, "http": {"request": {"id": CANARY}},
            "openzev": {"token": CANARY}, "log": {"logger": CANARY}, "event": {"action": CANARY},
        }
        event = json.loads(log_line(Event.INVOICE_GENERATED, **fields))
        self.assertTrue(event.pop("@timestamp").endswith("+00:00"))
        self.assertEqual(event, {
            "ecs": {"version": "9.6.0"}, "service": {"name": "openzev"},
            "log": {"level": "INFO", "logger": "invoices.tasks"}, "message": "Generated invoice",
            "event": {"kind": "event", "action": "invoice-generated"},
            "openzev": {"invoice_id": str(pk), "generated": 2},
        })
        line = log_line(Event.INVOICE_GENERATED, output="plain", **fields)
        self.assertIn(f"INFO invoices.tasks Generated invoice invoice_id={pk}", line)
        self.assertNotIn(CANARY, line)
        self.assertNotIn("CH123", line)
        self.assertEqual(json.loads(log_line(Event.FETCH_FAILED, error_code="timeout"))["error"], {"code": "timeout"})

    def test_json_lines_stream(self):
        stream = StringIO()
        handler = SafeStreamHandler(stream)
        handler.setFormatter(SafeFormatter("json"))
        for message in (f"unsafe\n{CANARY}", Event.WORKER_READY):
            handler.handle(logging.LogRecord("worker", logging.INFO, __file__, 42, message, (), None, "boot"))
        lines = stream.getvalue()
        self.assertNotIn(CANARY, lines)
        self.assertTrue(lines.endswith("\n"))
        first, second = [json.loads(line) for line in lines.splitlines()]
        self.assertEqual(first["log"]["origin"], {"function": "boot", "file": {"line": 42}})
        self.assertNotIn("origin", second["log"])
        self.assertEqual(second["event"]["action"], "worker-ready")
        self.assertNotIn("openzev", second)

    def test_untrusted_text_and_exceptions(self):
        for output in ("json", "plain"):
            try:
                raise RuntimeError(f"redis://root:{CANARY}@localhost") from ValueError(CANARY)
            except RuntimeError:
                for name, message, args in (
                    ("invoices.tasks", "Sent invoice %s to %s", (CANARY, "person@example.com")),
                    ("zev.geocoding", f"Ada Example\n{CANARY}", ()),
                    ("django.request", "Not Found: %s", (f"/signin/{CANARY}",)),
                    ("gunicorn.error", f"Invalid request {CANARY}", ()),
                    ("celery.app.trace", "Task %(name)s", ({"name": CANARY},)),
                    ("urllib3.connectionpool", f"GET /?s={CANARY}", ()),
                ):
                    line = log_line(
                        message, *args, name=name, output=output,
                        exc_text=CANARY, stack_info=CANARY, data={"args": CANARY},
                    )
                    self.assertIn("RuntimeError", line)
                    if output == "json":
                        error = json.loads(line)["error"]
                        self.assertEqual(error["type"], "RuntimeError")
                        self.assertIn(":test_untrusted_text_and_exceptions:", error["stack_trace"])
                        self.assertLessEqual(len(error["stack_trace"].split(" > ")), 6)
                        self.assertNotIn(__file__, line)
                    self.assertEqual(len(line.splitlines()), 1)
                    for raw in (CANARY, "Ada Example", "person@example.com", "redis://", "/signin/"):
                        self.assertNotIn(raw, line)

    def test_stream_failure_does_not_dump_record(self):
        stream = StringIO()
        stream.close()
        handler = SafeStreamHandler(stream)
        handler.setFormatter(SafeFormatter("json"))
        record = logging.LogRecord("accounts", logging.ERROR, __file__, 1, "%s", (CANARY,), None)
        with mock.patch("config.logging.os.write") as write:
            handler.handle(record)
            handler.handle(record)
        write.assert_called_once()
        fd, line = write.call_args.args
        self.assertEqual(fd, 2)
        self.assertEqual(json.loads(line)["message"], "Log record dropped")
        self.assertNotIn(CANARY.encode(), line)
        with mock.patch("config.logging.os.write", side_effect=OSError(CANARY)):
            SafeStreamHandler(stream).handleError(record)

    def test_task_outcomes_omit_arguments_results_and_errors(self):
        payload = dict.fromkeys(("args", "kwargs", "return_value", "exc", "traceback"), CANARY)
        payload["runtime"] = 1.234
        for template, message, outcome in (
            (LOG_FAILURE, "Task failed", "failure"),
            (LOG_RETRY, "Task retry", None),
            (LOG_SUCCESS, "Task succeeded", "success"),
        ):
            line = log_line(template, payload, name="celery.app.trace", data=payload)
            row = json.loads(line)
            self.assertEqual(row["message"], message)
            self.assertEqual(row["event"]["action"], message.lower().replace(" ", "-"))
            self.assertEqual(row["event"].get("outcome"), outcome)
            self.assertEqual(row["event"].get("duration"), 1_234_000_000 if outcome == "success" else None)
            self.assertNotIn(CANARY, line)

    def test_django_gunicorn_and_celery_share_handlers(self):
        # dictConfig replaces every root handler. Isolate it from the test runner.
        code = """
import logging, runpy, django
from celery import signals
from gunicorn.config import Config
from config.logging import Event
cfg = Config()
deployed = runpy.run_path('gunicorn.conf.py')
for key in ('accesslog', 'logger_class', 'logconfig_dict'):
    cfg.set(key, deployed[key])
server = cfg.logger_class(cfg)
django.setup()
server.setup(cfg)
logging.getLogger('invoices.tasks').info(Event.EMAIL_SENT)
logging.getLogger('django.security').warning('PRIVATE_REQUEST_TOKEN')
request = logging.getLogger('django.request')
request.error('PRIVATE_REQUEST_TOKEN', extra={'status_code': 500})
try:
    raise RuntimeError('PRIVATE_REQUEST_TOKEN')
except RuntimeError:
    request.exception('PRIVATE_REQUEST_TOKEN', extra={'status_code': 500})
server.error('PRIVATE_REQUEST_TOKEN')
signals.setup_logging.send(sender=None, loglevel=logging.DEBUG)
logging.getLogger('celery.task').info(Event.INVOICE_GENERATED)
logging.getLogger('invoices.tasks').debug(Event.INVOICE_FAILED)
"""
        result = subprocess.run(
            [sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings", "DEBUG": "True",
                 "LOG_FORMAT": "json", "LOG_LEVEL": "INFO"},
            capture_output=True, text=True, check=True, timeout=60,
        )
        self.assertNotIn(CANARY, result.stdout + result.stderr)
        messages = [json.loads(line)["message"] for line in result.stderr.splitlines() if line.startswith("{")]
        for message in ("Sent invoice email", "Request rejected", "Request failed", "Generated invoice"):
            self.assertEqual(messages.count(message), 1)
        self.assertNotIn("Invoice generation failed", messages)


class CorrelationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_request_reset(self):
        def view(request):
            request.user = SimpleLazyObject(lambda: self.fail("logging evaluated the session"))
            event = json.loads(log_line(Event.EMAIL_SENT))
            self.assertEqual(event["http"], {"request": {"id": request.audit_request_id}})
            self.assertNotIn("user", event)
            request.user = SimpleNamespace(is_authenticated=True, pk=27)
            self.assertEqual(json.loads(log_line(Event.EMAIL_SENT))["user"], {"id": "27"})
            raise RuntimeError(CANARY)

        middleware = AuditRequestContextMiddleware(view)
        for request in (self.factory.get("/"), self.factory.get("/", HTTP_X_REQUEST_ID="bad id")):
            with self.assertRaises(RuntimeError):
                middleware(request)
            self.assertEqual(current_context.get().fields(), {})

    def access_logger(self):
        # Use real Gunicorn configuration without installing process-wide handlers.
        server = AccessLogger.__new__(AccessLogger)
        server.cfg = Config()
        server.cfg.set("accesslog", "-")
        server.access_log = logging.getLogger("gunicorn.access")
        return server

    def test_gunicorn_without_status(self):
        with self.assertLogs("gunicorn.access", level="WARNING") as logs:
            self.access_logger().access(None, None, {}, timedelta())
        row = json.loads(SafeFormatter("json").format(logs.records[0]))
        self.assertEqual(row["log"]["level"], "WARNING")
        self.assertNotIn("http", row)

    def test_gunicorn_after_request(self):
        request_id = str(uuid4())
        request = self.factory.get(
            f"/api/v1/public/invoices/{CANARY}/?s={CANARY}", HTTP_X_REQUEST_ID=request_id,
            HTTP_AUTHORIZATION=f"Bearer {CANARY}", HTTP_X_FORWARDED_FOR=CANARY, HTTP_USER_AGENT=CANARY,
            HTTP_COOKIE=CANARY, HTTP_REFERER=CANARY,
        )
        request.META["gunicorn.socket"] = object()
        request.resolver_match = SimpleNamespace(url_name="public-invoice")
        server = self.access_logger()
        with (
            self.assertNoLogs("openzev.access"),
            self.assertLogs("gunicorn.access", level="INFO") as logs,
        ):
            AuditRequestContextMiddleware(lambda req: HttpResponse(status=403))(request)
            self.assertEqual(current_context.get().fields(), {})
            server.access(SimpleNamespace(status=f"403 {CANARY}"), None, request.META,
                          timedelta(seconds=1, microseconds=234))
        record, = logs.records
        line = SafeFormatter("json").format(record)
        self.assertNotIn(CANARY, line)
        event = json.loads(line)
        self.assertNotIn(request_id, line)
        self.assertEqual(request.audit_request_id, request_id)
        fingerprint = "sha256-" + sha256(request_id.encode()).hexdigest()[:32]
        self.assertEqual(event["http"], {
            "request": {"id": fingerprint, "method": "GET"}, "response": {"status_code": 403},
        })
        self.assertEqual(event["openzev"], {"view": "public-invoice"})
        self.assertEqual(event["event"], {"kind": "event", "action": "access", "duration": 1_000_234_000})
        self.assertIn("duration_ms=1000", SafeFormatter("plain").format(record))

    def test_publish_request_context(self):
        headers = {"other": CANARY}
        client_id = "sha256-" + "b" * 32
        request = self.factory.get("/", HTTP_X_REQUEST_ID=client_id)
        request.user = SimpleNamespace(is_authenticated=True, pk=17)

        def view(req):
            signals.before_task_publish.send(sender="invoices.tasks.send_invoice_email_task", headers=headers)
            return HttpResponse()

        with self.assertLogs("openzev.access", level="INFO") as logs:
            AuditRequestContextMiddleware(view)(request)
        event = json.loads(SafeFormatter("json").format(logs.records[0]))
        self.assertEqual(request.audit_request_id, client_id)
        self.assertNotIn(client_id, str(event))
        request_id = event["http"]["request"]["id"]
        self.assertEqual(request_id, "sha256-" + sha256(client_id.encode()).hexdigest()[:32])
        self.assertEqual(headers["openzev_request_id"], request_id)
        self.assertEqual(headers["openzev_correlation_id"], request_id)
        self.assertEqual(headers["other"], CANARY)
        self.assertEqual(headers["openzev_user_id"], 17)
        signals.before_task_publish.send(sender="invoices.tasks.send_invoice_email_task", headers=headers)
        self.assertEqual(headers, {"other": CANARY})

    def test_worker_context_and_child_publication(self):
        request_id = "sha256-" + "a" * 32
        headers = {"openzev_request_id": request_id, "openzev_user_id": 17, "openzev_correlation_id": request_id}
        task_id, workflow = str(uuid4()), str(uuid4())
        task = SimpleNamespace(name="tariffs.tasks.fetch_dynamic_prices", request=Context(headers=headers))
        bind_task_context(task, task_id, {"correlation_id": workflow, "token": CANARY})
        try:
            event = json.loads(log_line(Event.FETCH_FAILED))
            self.assertEqual(event["http"], {"request": {"id": request_id}})
            self.assertEqual(event["user"], {"id": "17"})
            self.assertEqual(event["openzev"], {
                "task_id": task_id, "task_name": task.name, "correlation_id": workflow,
            })
            self.assertNotIn("trace", event)
            child = {}
            signals.before_task_publish.send(sender=task.name, headers=child)
            self.assertEqual(child["openzev_request_id"], request_id)
            self.assertEqual(child["openzev_correlation_id"], workflow)
        finally:
            reset_task_context(task)
        self.assertEqual(current_context.get().fields(), {})
        task.request = Context(correlation_id=CANARY)
        bind_task_context(task, task_id, {})
        try:
            self.assertEqual(current_context.get().fields(), {
                "task_id": task_id, "task_name": task.name, "correlation_id": task_id,
            })
        finally:
            reset_task_context(task)

    def test_eager_failure_restores_request(self):
        task = cleanup_expired_oauth_tokens

        def view(request):
            def run():
                fields = json.loads(log_line(Event.EMAIL_SENT))
                self.assertEqual(fields["openzev"]["task_name"], task.name)
                self.assertEqual(fields["openzev"]["correlation_id"], request.audit_request_id)
                self.assertEqual(fields["http"]["request"]["id"], request.audit_request_id)
                raise RuntimeError(CANARY)

            with mock.patch.object(task, "run", side_effect=run):
                result = task.apply(throw=False)
            self.assertIsInstance(result.result, RuntimeError)
            self.assertEqual(current_context.get().fields(), {"request_id": request.audit_request_id})
            return HttpResponse()

        AuditRequestContextMiddleware(view)(self.factory.get("/"))
        self.assertEqual(current_context.get().fields(), {})
