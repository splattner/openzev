"""Instance gauges for the dedicated exporter. Never use row values as labels."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Count, Func, IntegerField, Min, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from prometheus_client import CollectorRegistry, ProcessCollector
from prometheus_client.core import GaugeMetricFamily

from accounts.models import AppSettings, UserRole
from audit.models import AuditActionCategory, AuditEvent, AuditEventStatus
from exports.models import ExportJob, ExportJobStatus
from invoices.models import EmailLog, Invoice, InvoicePdfStatus
from invoices.readiness import newest_email_attempts
from metering.models import ImportLog, SdatResultStatus
from metrics_http import enabled, workload_registry
from tariffs.dynamic.models import DynamicTariffSource, FetchStatus

from .broker_health import probe_celery
from .logging import Event

logger = logging.getLogger(__name__)

_AUTH = Q(action_category=AuditActionCategory.AUTH)
_GOVERNANCE = Q(action_category=AuditActionCategory.GOVERNANCE)
_CHALLENGE_FAILURE = _AUTH & Q(action_type="auth.mfa.challenge_failed", status=AuditEventStatus.FAILED)
_SECURITY_SIGNALS = {
    "login_failure": _AUTH & Q(action_type="auth.login_failed", status=AuditEventStatus.FAILED),
    "oauth_failure": _AUTH & Q(
        action_type="oauth.login_failed", status__in=[AuditEventStatus.FAILED, AuditEventStatus.DENIED],
    ),
    # Anonymous noise must not mask failures tied to a known account.
    "mfa_failure": _CHALLENGE_FAILURE & ~Q(target_id=""),
    "unresolved_challenge": _CHALLENGE_FAILURE & Q(target_id=""),
    "reauth_failure": _AUTH & Q(
        action_type="auth.email_change.failed", status=AuditEventStatus.FAILED, metadata_json__reason="bad_password",
    ),
    "passkey_regression": _AUTH & Q(action_type="auth.passkey.sign_count_regression", status=AuditEventStatus.DENIED),
    "account_recovery": _AUTH & Q(status=AuditEventStatus.SUCCESS, action_type__in=[
        "auth.mfa.reset", "auth.mfa.recovery_used", "auth.password.recovered",
    ]),
    "credential_change": _AUTH & Q(status=AuditEventStatus.SUCCESS, action_type__in=[
        # Passkey registration also records auth.mfa.enrolled. Count it just once.
        "auth.mfa.enrolled", "auth.mfa.removed", "auth.passkey.removed", "auth.mfa.recovery_regenerated",
        "password.change", "password.reset", "password.set_initial", "auth.email_change.confirmed",
        "oauth.link", "oauth.unlink", "api_key.create", "api_key.revoke",
        "analytics_token.create", "analytics_token.revoke", "price_feed_token.create", "price_feed_token.revoke",
    ]),
    "privileged_change": Q(status=AuditEventStatus.SUCCESS) & (
        (_AUTH & Q(action_type="user.create", metadata_json__role=UserRole.ADMIN))
        | (_AUTH & Q(action_type="user.update", changes_json__role__after=UserRole.ADMIN))
        | (_GOVERNANCE & (
            Q(action_type__in=["oauth_provider.create", "oauth_provider.delete"])
            | (Q(action_type="oauth_provider.update") & (~Q(changes_json={}) | Q(metadata_json__client_secret_rotated=True)))
            | Q(action_type="app_settings.update", changes_json__has_any_keys=AppSettings.MFA_POLICY_FIELDS)
        ))
    ),
    "access_denied": Q(status=AuditEventStatus.DENIED) & (
        _GOVERNANCE
        | Q(action_category=AuditActionCategory.PARTICIPANT, action_type__in=[
            "participant.link_account", "participant.unlink_account",
        ])
        | Q(action_category=AuditActionCategory.IMPORT, action_type__in=["import.upload", "import.preview_csv"])
        | Q(action_category=AuditActionCategory.SYSTEM, action_type="mcp.tool.call")
        # Exclude separately counted denials, enrolment prompts and account maintenance refusals.
        | (_AUTH & ~Q(action_type__in=[
            "oauth.login_failed", "auth.passkey.sign_count_regression", "auth.mfa.enrolment_required",
            "user.delete", "auth.email_change.failed",
        ]))
    ),
}
_HOURLY_SIGNALS = ("login_failure", "mfa_failure")


def _counts(queryset, statuses, field="status", **extra):
    return queryset.aggregate(
        **{status: Count("pk", filter=Q(**{field: status})) for status in statuses},
        **extra,
    )


def _by_status(name, description, statuses, counts):
    gauge = GaugeMetricFamily(name, description, labels=["status"])
    for status in statuses:
        gauge.add_metric([status], counts[status])
    return gauge


def _database_metrics():
    now = timezone.now()
    emails = _counts(newest_email_attempts(EmailLog.objects.all()), EmailLog.Status)
    yield _by_status(
        "openzev_invoice_emails", "Latest delivery attempt per unpaid, uncancelled invoice.", EmailLog.Status, emails,
    )
    pdfs = _counts(Invoice.objects.all(), InvoicePdfStatus, "pdf_status")
    yield _by_status("openzev_invoice_pdfs", "Invoices by PDF state.", InvoicePdfStatus, pdfs)

    cutoff = now - timedelta(seconds=settings.EXPORT_RUNNER_TIMEOUT_S)
    jobs = _counts(
        ExportJob.objects.all(), ExportJobStatus,
        queued_overdue=Count("pk", filter=Q(status=ExportJobStatus.QUEUED, created_at__lt=cutoff)),
        running_overdue=Count("pk", filter=Q(status=ExportJobStatus.RUNNING, started_at__lt=cutoff)),
    )
    yield _by_status("openzev_export_jobs", "Export jobs.", ExportJobStatus, jobs)
    overdue = GaugeMetricFamily(
        "openzev_export_jobs_overdue", "Jobs in this state longer than the runner timeout.", labels=["status"],
    )
    overdue.add_metric([ExportJobStatus.QUEUED], jobs["queued_overdue"])
    overdue.add_metric([ExportJobStatus.RUNNING], jobs["running_overdue"])
    yield overdue

    sources = _counts(
        DynamicTariffSource.objects.filter(enabled=True), FetchStatus, "last_fetch_status",
        oldest=Min(Coalesce("last_success_at", "created_at")),
        never=Count("pk", filter=Q(last_success_at__isnull=True)),
    )
    yield _by_status(
        "openzev_dynamic_tariff_sources", "Enabled tariff sources by last fetch state.", FetchStatus, sources,
    )
    yield GaugeMetricFamily(
        "openzev_dynamic_tariff_sources_never_succeeded",
        "Enabled sources without a successful fetch.", value=sources["never"],
    )
    if sources["oldest"] is not None:
        yield GaugeMetricFamily(
            "openzev_dynamic_tariff_oldest_fetch_reference_timestamp_seconds",
            "Oldest last success among enabled sources, using creation for sources with no success.",
            value=sources["oldest"].timestamp(),
        )

    # Stored diagnostics can be truncated. Count affected files separately.
    length = "jsonb_array_length" if connection.vendor == "postgresql" else "json_array_length"
    imports = ImportLog.objects.filter(created_at__gte=now - timedelta(days=1)).aggregate(
        files=Count("*"),
        affected=Count("pk", filter=~Q(errors=[]) | Q(result_status=SdatResultStatus.REJECTED)),
        entries=Sum(Func("errors", function=length, output_field=IntegerField()), default=0),
    )
    yield GaugeMetricFamily("openzev_imports_last_24h", "Metering import logs in the last day.", value=imports["files"])
    yield GaugeMetricFamily(
        "openzev_imports_with_errors_last_24h", "Files with stored errors or SDAT rejection in the last day.",
        value=imports["affected"],
    )
    yield GaugeMetricFamily(
        "openzev_import_error_entries_last_24h", "Stored error entries in the last day, including truncation notices.",
        value=imports["entries"],
    )

    hour_ago = now - timedelta(hours=1)
    recent = Q(created_at__gt=now - timedelta(minutes=10), created_at__lte=now)
    hourly = Q(created_at__gt=hour_ago, created_at__lte=now)
    audit = _counts(
        AuditEvent.objects.filter(created_at__gte=hour_ago), AuditEventStatus,
        **{name: Count("pk", filter=recent & match) for name, match in _SECURITY_SIGNALS.items()},
        **{f"{name}_hour": Count("pk", filter=hourly & _SECURITY_SIGNALS[name]) for name in _HOURLY_SIGNALS},
    )
    yield _by_status("openzev_audit_events_last_hour", "Audit events in the last hour.", AuditEventStatus, audit)
    security = GaugeMetricFamily(
        "openzev_security_events_last_10m", "Selected security audit events in the last ten minutes.", labels=["signal"],
    )
    for name in _SECURITY_SIGNALS:
        security.add_metric([name], audit[name])
    yield security
    failures = GaugeMetricFamily(
        "openzev_security_events_last_hour", "Password and identified MFA failures in the last hour.", labels=["signal"],
    )
    for name in _HOURLY_SIGNALS:
        failures.add_metric([name], audit[f"{name}_hour"])
    yield failures


class InstanceCollector:
    def collect(self):
        success = GaugeMetricFamily(
            "openzev_metrics_collection_success", "1 when the reading is available, 0 otherwise.", labels=["collector"],
        )
        try:
            # Publish the whole DB snapshot or none of it. Never turn missing data into zeroes.
            snapshot = list(_database_metrics())
        except Exception:
            logger.exception(Event.METRICS_DATABASE_FAILED)
            success.add_metric(["database"], 0)
        else:
            success.add_metric(["database"], 1)
            yield from snapshot

        try:
            celery = probe_celery()
        except Exception:
            logger.exception(Event.METRICS_BROKER_FAILED)
            celery = {}
        for key, description in (
            ("workers_responding", "Celery workers responding to ping."),
            ("queue_depth", "Messages waiting in the default Celery queue."),
        ):
            value = celery.get(key)
            available = type(value) is int and value >= 0
            success.add_metric([key], int(available))
            if available:
                yield GaugeMetricFamily(f"openzev_celery_{key}", description, value=value)
        if enabled("METRICS_WORKLOADS_ENABLED"):
            try:
                readings = list(workload_registry().collect())
            except Exception:
                success.add_metric(["workload"], 0)
            else:
                success.add_metric(["workload"], 1)
                yield from readings
        yield success


def metrics_registry():
    registry = CollectorRegistry()
    ProcessCollector(registry=registry)
    registry.register(InstanceCollector())
    return registry
