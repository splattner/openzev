"""Allowlist fields on records handled by this configuration."""
from collections import deque
from datetime import UTC, datetime
from enum import StrEnum
import json
import logging
import os

from django.core.exceptions import ImproperlyConfigured

from audit.constants import SENSITIVE_KEYS
from .log_context import account_id, code_name, correlation_key, current_context, uuid_string

ECS_VERSION = "9.6.0"
HTTP_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE")
ERROR_CODES = frozenset({
    "invalid_url", "public_url", "host_unresolved", "http_status", "download_failed",
    "timeout", "proxy_required", "document_size", "import_json", "invalid_response", "price_conflict",
    "destination_unavailable", "encryption_failed", "invalid_archive", "restore_blocked", "restore_requires_review",
    "database_rejected", "unexpected", "restore_failed", "import_url",
    "mfa_key_missing", "mfa_key_invalid", "mfa_key_mismatch",
    "proxy_untrusted", "proxy_chain_short", "proxy_address_invalid", "proxy_scheme_invalid",
    "oauth_token_request", "oauth_token_response", "oauth_userinfo",
    "credential_key_missing", "credential_key_invalid", "credential_unreadable",
    "csrf_failed", "csrf_origin", "csrf_referer", "csrf_cookie", "csrf_token",
    "pdf_checker_failed", "pdf_checker_timeout", "pdf_scan_failed", "pdf_scan_reply", "pdf_scan_timeout",
    "link_throttle", "link_cache", "link_prepare", "link_publish",
})


class Event(StrEnum):
    """Only fixed, reviewed messages can be copied to the output."""
    ACCESS = "HTTP request"
    WORKER_READY = "Worker ready"
    BEAT_READY = "Scheduler ready"
    METRICS_READY = "Metrics server ready"
    METRICS_DATABASE_FAILED = "Database metrics unavailable"
    METRICS_BROKER_FAILED = "Broker metrics unavailable"
    METRICS_RECORD_FAILED = "Could not record workload metric"
    METRICS_FAILED = "Metrics request failed"
    TASK_SUCCEEDED = "Task succeeded"
    TASK_FAILED = "Task failed"
    TASK_RETRY = "Task retry"
    TASK_DIAGNOSTIC = "Task diagnostic"
    ALERT_RECIPIENT_INVALID = "JOB_FAILURE_ALERT_EMAIL must contain one valid email address"
    ALERT_QUEUE_FAILED = "Could not queue job failure alert"
    ALERT_DELIVERY_FAILED = "Could not deliver job failure alert"
    REQUEST_REJECTED = "Request rejected"
    PROXY_CHAIN_REJECTED = "Forwarded request information rejected"
    REQUEST_FAILED = "Request failed"
    INVOICE_GENERATED = "Generated invoice"
    INVOICE_FAILED = "Invoice generation failed"
    INVOICE_MISSING = "Invoice missing at task start"
    CREDIT_MISSING = "Credit missing at task start"
    ZEV_MISSING = "Community missing at task start"
    AUDIT_FAILED = "Could not record audit event"
    LOGIN_LIMIT_UNAVAILABLE = "Password sign-in rate limit unavailable"
    LOGIN_ADDRESS_UNAVAILABLE = "Password sign-in using shared fallback network limit"
    ASSIGNMENT_GAPS = "Excluded readings in assignment gaps"
    LINK_QUEUE_FAILED = "Could not queue account link"
    LINK_REQUEST_MISSING = "Account link request missing or already claimed"
    LINK_REQUEST_EXPIRED = "Account link request expired"
    LINK_RESERVATION_MISSING = "Account link reservation missing before delivery"
    LINK_DELIVERY_FAILED = "Account link issuance or delivery failed"
    LINK_RESERVATION_FAILED = "Could not release account link reservation"
    LINK_RECORD_FAILED = "Could not record account link delivery"
    LINK_TEMPLATE_FALLBACK = "Invalid account link template, using default"
    MAGIC_LINK_FAILED = "Magic-link delivery failed"
    REGISTRATION_LINK_FAILED = "Registration link delivery failed"
    ONBOARDING_LINK_FAILED = "Onboarding link delivery failed"
    ACCESS_EMAIL_FAILED = "Community access email delivery failed"
    CHARTS_FAILED = "Public invoice charts failed"
    PREVIEW_FAILED = "PDF preview rendering failed"
    PDF_CLEANUP_FAILED = "Could not remove orphaned PDF"
    INBOX_CHECK_FAILED = "Inbox document check unavailable"
    INBOX_SCAN_BLOCKED = "Inbox document blocked by scanner"
    INVOICE_DELETED = "Invoice deleted before email delivery"
    NO_RECIPIENT = "Skipped invoice email without recipient"
    TEMPLATE_FALLBACK = "Invoice email template failed, using defaults"
    EMAIL_FAILED = "Invoice email failed"
    EMAIL_SENT = "Sent invoice email"
    EMAIL_SUPERSEDED = "Skipped invoice email attempt that is no longer open"
    EMAIL_UNCONFIRMED = "Invoice email delivery is unknown"
    DELIVERY_FAILED = "Invoice sent but recording delivery failed"
    DOCUMENT_EMAIL_TEMPLATE_FALLBACK = "Document email template failed, using defaults"
    DOCUMENT_EMAIL_QUEUE_UNCONFIRMED = "Could not confirm document email queueing"
    DOCUMENT_EMAIL_BROKER_FAILED = "Document email broker connection failed"
    DOCUMENT_EMAIL_QUEUE_SKIPPED = "Skipped queueing document emails"
    DOCUMENT_EMAIL_FAILED = "Document email attempt failed"
    DOCUMENT_EMAIL_SENT_AUDIT_FAILED = "Document email sent but recording delivery failed"
    DOCUMENT_EMAIL_AUDIT_FAILED = "Could not record document email failure"
    PDF_SUPERSEDED = "Invoice PDF generation superseded"
    PDF_QUEUE_FAILED = "Could not queue PDF generation"
    PDF_STATUS_FAILED = "Could not record PDF status"
    PDF_SKIPPED = "Skipped unavailable PDF in invoice archive"
    PUBLIC_SNAPSHOT_OPEN_FAILED = "Could not open delivered PDF for public access"
    PUBLIC_INVOICE_PDF_OPEN_FAILED = "Could not open invoice file for public access"
    PDF_FAILED = "Invoice PDF generation failed"
    PDF_SAVED = "Saved invoice PDF"
    QR_FALLBACK = "Moved inline QR to a dedicated payment page"
    QR_SKIPPED = "Skipped QR generation"
    CREDIT_DELETED = "Credit deleted during PDF generation"
    CREDIT_SAVED = "Saved credit note PDF"
    CREDIT_FAILED = "Credit note PDF generation failed"
    INVOICES_GENERATED = "Finished bulk invoice generation"
    PDFS_GENERATED = "Finished bulk PDF generation"
    RUN_SUPERSEDED = "Skipped invoice generation run that is no longer open"
    EXPORT_COMPLETED = "Export completed"
    EXPORT_FAILED = "Export failed"
    EXPORT_STORAGE_FAILED = "Could not store export"
    EXPORT_PUBLISH_FAILED = "Could not publish export"
    EXPORT_DISCARDED = "Discarded result of stopped export"
    EXPORT_CLEANUP_FAILED = "Export cleanup failed"
    BACKUP_COMPLETED = "Backup completed"
    BACKUP_FAILED = "Backup failed"
    JOB_STALLED = "Marked stalled job as failed"
    BACKUP_SWEEP_FAILED = "Backup sweep failed"
    BACKUP_QUEUE_FAILED = "Could not enqueue scheduled backup"
    VERIFICATION_FAILED = "Backup verification failed"
    BACKUP_ORPHANED = "Archive stored after backup job stopped"
    RESTORE_COMPLETED = "Restore completed"
    RESTORE_FAILED = "Restore failed"
    RESTORE_REFUSED = "Restore refused"
    RESTORE_STOPPED = "Restore stopped before completion"
    RESTORE_READ_FAILED = "Could not read backup data"
    RESTORE_CLEANUP_FAILED = "Could not clean up after failed restore"
    RESTORE_ROLLBACK_FAILED = "Could not restore original file after failed restore"
    METERING_SCAN_FAILED = "Could not check community metering coverage"
    METERING_MAIL_FAILED = "Could not deliver metering alert"
    READINGS_REJECTED = "Database rejected archived readings"
    SUPPLEMENTARY_REJECTED = "Database rejected archived supplementary readings"
    SOURCE_SETTINGS_KEPT = "Kept existing tariff source settings during import"
    SOURCE_MISSING = "Skipped missing dynamic tariff source"
    SOURCE_BUSY = "Skipped busy dynamic tariff source"
    FETCH_FAILED = "Tariff fetch failed"
    OAUTH_EXCHANGE_FAILED = "OAuth provider request failed"
    CREDENTIAL_UNREADABLE = "Could not read a stored provider or link credential"
    TOTP_SECRET_UNREADABLE = "Could not read authenticator secret"
    TOTP_SETUP_FAILED = "Could not start authenticator setup"
    FETCH_PARTIAL = "Some tariff windows could not be fetched"
    SDAT_PICKUP_FAILED = "SDAT pickup failed"
    SDAT_FAILED = "SDAT processing attempt failed"
    SDAT_REVIEW = "SDAT receipt requires operator review"
    LOOKUP_FAILED = "Geocoding lookup failed"
    LOOKUP_INVALID = "Invalid geocoding response"
    CACHE_FAILED = "Geocoding cache read failed"


def log_access(logger, fields, method, status, seconds):
    if status is None or 400 <= status < 500:
        level = logging.WARNING
    else:
        level = logging.ERROR if status >= 500 else logging.INFO
    logging.getLogger(logger).log(level, Event.ACCESS, extra={
        **fields, "method": method, "status": status, "duration_ns": round(seconds * 1_000_000_000),
    })


def _event_fields(record):
    # Never stringify an arbitrary object or trust extras to set correlation.
    fields = {}
    for key in ("invoice_id", "credit_id", "zev_id", "job_id", "source_id", "email_log_id", "document_id"):
        if value := uuid_string(record.__dict__.get(key)):
            fields[key] = value
    for key in ("generated", "failed", "omitted", "pdf_failed", "size_bytes", "proxy_hop",
                "personal_consumption", "personal_production", "community_consumption", "community_production"):
        value = record.__dict__.get(key)
        if type(value) is int and 0 <= value < 2**63:
            fields[key] = value
    if type(record.__dict__.get("dry_run")) is bool:
        fields["dry_run"] = record.dry_run
    code = record.__dict__.get("error_code")
    if type(code) is str and code in ERROR_CODES:
        fields["error_code"] = code
    if record.msg is Event.OAUTH_EXCHANGE_FAILED:
        status = record.__dict__.get("status")
        if type(status) is int and 100 <= status <= 599:
            fields["status"] = status
    # Sensitive failures can report a class without attaching an exception or traceback.
    exception_class = record.__dict__.get("exception_class")
    if type(exception_class) is type and issubclass(exception_class, Exception):
        fields["exception_type"] = code_name(exception_class.__name__) or "Exception"
    return {key: value for key, value in fields.items() if key not in SENSITIVE_KEYS}


def _access_fields(record):
    fields = {}
    if value := correlation_key(getattr(record, "request_id", None)):
        fields["request_id"] = value
    if value := account_id(getattr(record, "user_id", None)):
        fields["user_id"] = value
    if value := code_name(getattr(record, "view", None)):
        fields["view"] = value
    method = getattr(record, "method", None)
    if type(method) is str and method in HTTP_METHODS:
        fields["method"] = method
    for key in ("status", "duration_ns"):
        value = record.__dict__.get(key)
        if type(value) is int and 0 <= value < 2**63:
            fields[key] = value
    return fields


def _known_message(record):
    if type(record.msg) is Event:
        return record.msg
    if record.name == "celery.app.trace":
        # Celery interpolates arguments, results and exception reprs here.
        from celery.app.trace import LOG_FAILURE, LOG_RETRY, LOG_SUCCESS

        if type(record.msg) is str:
            return {
                LOG_SUCCESS: Event.TASK_SUCCEEDED,
                LOG_FAILURE: Event.TASK_FAILED,
                LOG_RETRY: Event.TASK_RETRY,
            }.get(record.msg, Event.TASK_DIAGNOSTIC)
    if record.name.startswith("django.security"):
        return Event.REQUEST_REJECTED
    if record.name == "django.request":
        return Event.REQUEST_FAILED


def _stack_locations(tb):
    # Never format the exception, source, locals, paths or chained exceptions.
    frames = deque(maxlen=6)
    while tb is not None:
        frame = tb.tb_frame
        module = code_name(frame.f_globals.get("__name__")) or "unknown"
        function = code_name(frame.f_code.co_name) or "unknown"
        if type(tb.tb_lineno) is int and tb.tb_lineno > 0:
            frames.append(f"{module}:{function}:{tb.tb_lineno}")
        tb = tb.tb_next
    return " > ".join(frames)


def _ecs_document(timestamp, level, logger, message, fields, origin):
    """Map the fresh, allowlisted fields only. Never merge the original record."""
    event = {"kind": "event"}
    if type(message) is Event:
        event["action"] = message.name.lower().replace("_", "-")
    if message is Event.TASK_SUCCEEDED:
        event["outcome"] = "success"
    elif message is Event.TASK_FAILED:
        event["outcome"] = "failure"
    if "duration_ns" in fields:
        event["duration"] = fields.pop("duration_ns")
    document = {
        "@timestamp": timestamp,
        "ecs": {"version": ECS_VERSION},
        "service": {"name": "openzev"},
        "log": {"level": level, "logger": logger},
        "message": message,
        "event": event,
    }
    if origin is not None:
        document["log"]["origin"] = origin
    if "user_id" in fields:
        document["user"] = {"id": str(fields.pop("user_id"))}
    error = {key: fields.pop(field) for field, key in (
        ("exception_type", "type"), ("stack_trace", "stack_trace"), ("error_code", "code"),
    ) if field in fields}
    if error:
        document["error"] = error
    request = {}
    if "request_id" in fields:
        request["id"] = fields.pop("request_id")
    if "method" in fields:
        request["method"] = fields.pop("method")
    if request:
        document["http"] = {"request": request}
    if "status" in fields:
        document.setdefault("http", {})["response"] = {"status_code": fields.pop("status")}
    if fields:
        document["openzev"] = fields
    return document


class SafeFormatter(logging.Formatter):
    def __init__(self, output):
        super().__init__()
        self.output = output

    def format(self, record):
        timestamp = datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds")
        level = record.levelname
        logger = code_name(record.name) or "unknown"
        message = _known_message(record)
        origin = None
        if message is None:
            # A string without args can still be preformatted. Retain just the
            # call site, never getMessage(), formatException() or formatStack().
            function = code_name(record.funcName) or "unknown"
            origin = {"function": function, "file": {"line": record.lineno}}
            message = f"Diagnostic in {function} (line {record.lineno})"
        if record.msg is Event.ACCESS:
            fields = _access_fields(record)
        else:
            fields = current_context.get().fields()
            if type(record.msg) is Event:
                fields.update(_event_fields(record))
            elif message is Event.TASK_SUCCEEDED and type(record.args) is dict:
                runtime = record.args.get("runtime")
                if type(runtime) in (float, int) and 0 <= runtime < 2**63 / 1_000_000_000:
                    fields["duration_ns"] = round(runtime * 1_000_000_000)
        if record.exc_info and record.exc_info[0]:
            fields["exception_type"] = code_name(record.exc_info[0].__name__) or "Exception"
            if locations := _stack_locations(record.exc_info[2]):
                fields["stack_trace"] = locations
        if self.output == "plain":
            if "duration_ns" in fields:
                fields["duration_ms"] = fields.pop("duration_ns") // 1_000_000
            suffix = "".join(f" {key}={value}" for key, value in fields.items())
            return f"{timestamp} {level} {logger} {message}{suffix}"
        document = _ecs_document(timestamp, level, logger, message, fields, origin)
        return json.dumps(document, separators=(",", ":"))


class SafeStreamHandler(logging.StreamHandler):
    _reported_failure = False

    def filter(self, record):
        # Django logs responses again after middleware, outside our context.
        # Only the separate diagnostic for an exception adds information.
        if record.name == "django.request" and hasattr(record, "status_code") and not record.exc_info:
            return False
        return super().filter(record)

    def handleError(self, record):
        # Bypass logging and the broken stream. Report once per handler.
        if self._reported_failure:
            return
        self._reported_failure = True
        try:
            timestamp = datetime.now(UTC).isoformat(timespec="milliseconds")
            os.write(2, (
                f'{{"@timestamp":"{timestamp}","ecs":{{"version":"{ECS_VERSION}"}},'
                '"service":{"name":"openzev"},"log":{"level":"ERROR","logger":"openzev.logging"},'
                '"event":{"kind":"pipeline_error"},"message":"Log record dropped"}\n'
            ).encode())
        except OSError:
            pass  # stderr is unavailable too


def logging_config(*, debug, level="INFO", output=None):
    level = level.upper()
    output = ("plain" if debug else "json") if output is None else output.lower()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ImproperlyConfigured("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR or CRITICAL.")
    if output not in {"plain", "json"}:
        raise ImproperlyConfigured("LOG_FORMAT must be plain or json.")

    handler = {"()": SafeStreamHandler, "level": level, "formatter": "safe"}
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"safe": {"()": SafeFormatter, "output": output}},
        "handlers": {
            "console": handler,
            "access": {**handler, "stream": "ext://sys.stdout"},
            "null": {"class": "logging.NullHandler"},
        },
        "root": {"level": level, "handlers": ["console"]},
        "loggers": {
            "django": {"level": level, "handlers": [], "propagate": True},
            # Middleware handles runserver access. Keep actual exceptions from django.request.
            "django.server": {"handlers": ["null"], "propagate": False},
            "django.request": {"level": "ERROR"},
            "gunicorn.error": {"level": level, "handlers": [], "propagate": True},
            "gunicorn.access": {"level": level, "handlers": ["access"], "propagate": False},
            "openzev.access": {"level": level, "handlers": ["access"], "propagate": False},
            "celery": {"level": "WARNING", "handlers": [], "propagate": True},
            "celery.app.trace": {"level": level, "propagate": True},
            "celery.task": {"level": level, "handlers": [], "propagate": True},
            # Avoid SQL and per-glyph/per-page noise, especially during PDF generation.
            "django.db.backends": {"level": "WARNING"},
            "fontTools": {"level": "WARNING"},
            "weasyprint": {"level": "WARNING"},
        },
    }
