"""Exercise the exporter contract at the Prometheus text boundary."""

from contextlib import closing
from datetime import timedelta
from functools import partial
from http.client import HTTPConnection
from threading import Thread
from time import sleep
from unittest.mock import patch

import pytest
from django.core.management import call_command, CommandError
from django.db import OperationalError
from django.utils import timezone
from prometheus_client import generate_latest
from prometheus_client.parser import text_string_to_metric_families

from accounts.management.commands.run_metrics_server import _init_collector
from audit.models import AuditEvent
from config.logging import SafeFormatter
from config.metrics import metrics_registry
from exports.models import ExportJob
from invoices.models import EmailLog
from metering.models import ImportLog
from metrics_http import MetricsServer
from tariffs.dynamic.models import DynamicTariffSource
from testing.factories import InvoiceFactory

CANARY = "PRIVATE_42"
SERVER = "metrics_http"


def samples(output):
    assert CANARY not in output
    result = {}
    for family in text_string_to_metric_families(output):
        for sample in family.samples:
            assert set(sample.labels) <= {"status", "collector"}
            assert set(sample.labels.values()) <= {
                "database", "workers_responding", "queue_depth", "workload", "pending", "failed", "sent",
                "none", "ready", "queued", "running", "completed", "ok", "started", "success", "denied",
                "unknown",
            }
            result[sample.name, *sample.labels.values()] = sample.value
    return result


@pytest.mark.django_db
def test_fixed_query_budget_and_label_set(django_assert_num_queries, settings, owner_user):
    settings.EXPORT_RUNNER_TIMEOUT_S = 90
    now = timezone.now()
    with django_assert_num_queries(0):
        registry = metrics_registry()

    def scrape():
        with (
            patch("config.metrics.probe_celery", return_value={
                "workers_responding": 2, "queue_depth": 0, "detail": CANARY,
            }) as probe,
            patch("config.metrics.timezone.now", return_value=now),
            django_assert_num_queries(6),
        ):
            output = generate_latest(registry).decode()
        probe.assert_called_once_with()
        return output, samples(output)

    _, empty = scrape()
    assert empty["openzev_invoice_emails", "pending"] == 0
    assert empty["openzev_import_error_entries_last_24h",] == 0
    assert ("openzev_dynamic_tariff_oldest_fetch_reference_timestamp_seconds",) not in empty

    invoice = InvoiceFactory(pdf_status="failed", invoice_number=CANARY)
    pending = InvoiceFactory()
    for target, status in (
        (invoice, "failed"), (pending, "pending"), (InvoiceFactory(), CANARY),
        (InvoiceFactory(status="paid"), "failed"), (InvoiceFactory(status="cancelled"), "failed"),
    ):
        EmailLog.objects.create(invoice=target, recipient=owner_user.email, status=status, subject=CANARY)
    old = now - timedelta(hours=12)
    cutoff = now - timedelta(seconds=90)
    overdue = cutoff - timedelta(seconds=1)
    for status, started, created in (
        ("running", overdue, old), ("running", cutoff, old),
        ("queued", None, overdue), ("queued", None, cutoff), ("failed", None, old),
    ):
        job = ExportJob.objects.create(
            zev=invoice.zev, requester=owner_user, status=status, started_at=started,
            export_type="annual_statements", error_message=CANARY,
        )
        ExportJob.objects.filter(pk=job.pk).update(created_at=created)
    for index, (enabled, status, success) in enumerate((
        (True, "failed", old), (True, "pending", None), (True, "ok", now),
        (False, "failed", old - timedelta(days=1)),
    )):
        DynamicTariffSource.objects.create(
            label=CANARY, url=f"https://example.com/{CANARY}/{index}", tariff_type="grid",
            enabled=enabled, last_fetch_status=status, last_success_at=success, last_fetch_at=now,
        )
    for errors in ([], [CANARY, {"meter_id": CANARY}]):
        ImportLog.objects.create(
            zev=invoice.zev, imported_by=owner_user, source="csv", filename=CANARY, errors=errors,
        )
    ImportLog.objects.create(source="sdatch", result_status="rejected")
    expired_import = ImportLog.objects.create(source="csv", errors=[CANARY])
    ImportLog.objects.filter(pk=expired_import.pk).update(created_at=now - timedelta(days=2))
    for status in ("success", "failed", "denied", "queued", CANARY):
        AuditEvent.objects.create(
            actor_user=owner_user, zev=invoice.zev, summary=CANARY, status=status,
            action_category="auth", action_type=CANARY, target_type=CANARY,
        )
    expired = AuditEvent.objects.create(status="failed", summary=CANARY)
    AuditEvent.objects.filter(pk=expired.pk).update(created_at=old)

    output, values = scrape()
    for private in (invoice.pk, invoice.zev_id, invoice.participant_id, invoice.zev.name, owner_user.email):
        assert str(private) not in output
    assert values["openzev_metrics_collection_success", "database"] == 1
    assert values["openzev_invoice_emails", "pending"] == 1
    assert values["openzev_invoice_emails", "failed"] == 1
    assert values["openzev_invoice_pdfs", "failed"] == 1
    assert values["openzev_export_jobs", "running"] == 2
    assert values["openzev_export_jobs", "failed"] == 1
    assert values["openzev_export_jobs_overdue", "queued"] == 1
    assert values["openzev_export_jobs_overdue", "running"] == 1
    assert values["openzev_dynamic_tariff_sources", "failed"] == 1
    assert values["openzev_dynamic_tariff_sources_never_succeeded",] == 1
    assert values["openzev_dynamic_tariff_oldest_fetch_reference_timestamp_seconds",] == old.timestamp()
    assert values["openzev_imports_last_24h",] == 3
    assert values["openzev_imports_with_errors_last_24h",] == 2
    assert values["openzev_import_error_entries_last_24h",] == 2
    assert values["openzev_audit_events_last_hour", "failed"] == 1
    assert values["openzev_audit_events_last_hour", "success"] == 1
    assert values["openzev_celery_workers_responding",] == 2
    assert values["openzev_celery_queue_depth",] == 0

    for target in (invoice, pending):
        EmailLog.objects.create(invoice=target, recipient=owner_user.email, status="sent", subject=CANARY)
    InvoiceFactory.create_batch(8, pdf_status="ready")
    _, more = scrape()
    assert more["openzev_invoice_pdfs", "ready"] == 8
    assert more["openzev_invoice_emails", "pending"] == 0
    assert more["openzev_invoice_emails", "failed"] == 0
    assert more["openzev_invoice_emails", "sent"] == 2
    assert more.keys() == values.keys()


@pytest.mark.django_db
def test_partial_failure_omits_unavailable_values_and_recovers(caplog):
    registry = metrics_registry()
    with (
        patch.object(ImportLog.objects, "filter", side_effect=OperationalError(CANARY)),
        patch("config.metrics.probe_celery", return_value={
            "workers_responding": 0, "queue_depth": None, "detail": CANARY,
        }),
    ):
        values = samples(generate_latest(registry).decode())
    assert values["openzev_metrics_collection_success", "database"] == 0
    assert ("openzev_invoice_emails", "failed") not in values
    assert values["openzev_celery_workers_responding",] == 0
    assert values["openzev_metrics_collection_success", "queue_depth"] == 0
    assert ("openzev_celery_queue_depth",) not in values
    with patch("config.metrics.probe_celery", side_effect=RuntimeError(CANARY)):
        values = samples(generate_latest(registry).decode())
    assert values["openzev_metrics_collection_success", "database"] == 1
    assert values["openzev_metrics_collection_success", "workers_responding"] == 0
    assert ("openzev_celery_workers_responding",) not in values
    for record in caplog.records:
        assert CANARY not in SafeFormatter("json").format(record)


def test_combined_reader_keeps_instance_gauges_on_storage_failure(monkeypatch):
    monkeypatch.setenv("METRICS_WORKLOADS_ENABLED", "true")
    with (
        patch("config.metrics._database_metrics", return_value=[]),
        patch("config.metrics.probe_celery", return_value={"queue_depth": 3}),
        patch("config.metrics.workload_registry", side_effect=OSError(CANARY)),
    ):
        values = samples(generate_latest(metrics_registry()).decode())
    assert values["openzev_metrics_collection_success", "workload"] == 0
    assert values["openzev_metrics_collection_success", "database"] == 1
    assert values["openzev_celery_queue_depth",] == 3


def test_disabled_and_invalid_settings_never_bind(settings):
    with patch(f"{SERVER}.MetricsServer") as server:
        settings.METRICS_ENABLED = False
        with pytest.raises(CommandError, match="disabled"):
            call_command("run_metrics_server")
        settings.METRICS_ENABLED = True
        for invalid in ("0", "8000", "8080", "65536", CANARY):
            settings.METRICS_PORT = invalid
            with pytest.raises(CommandError, match="METRICS_PORT") as exc:
                call_command("run_metrics_server")
            assert CANARY not in str(exc.value)
        settings.METRICS_PORT = "9100"
        settings.METRICS_PATH = f"/?token={CANARY}"
        with pytest.raises(CommandError, match="METRICS_PATH") as exc:
            call_command("run_metrics_server")
        assert CANARY not in str(exc.value)
        server.assert_not_called()


@pytest.mark.django_db
def test_no_application_route(client, settings):
    settings.METRICS_ENABLED = True
    for path in ("/metrics", "/metrics/", "/api/v1/metrics/"):
        assert client.get(path, secure=True).status_code == 404


def test_listener_rejects_other_routes_and_hides_errors(capsys):
    with MetricsServer(("127.0.0.1", 0), "/internal/metrics", bytes) as server:
        assert server.scrape() == b""
        assert server.collector is None

        def request(method, path):
            with closing(HTTPConnection(*server.server_address, timeout=5)) as client:
                client.request(method, path)
                response = client.getresponse()
                return response.status, response.read().decode()

        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            with patch.object(server, "scrape", side_effect=RuntimeError(CANARY)) as generate:
                for path in ("/", "/metrics", f"/api/?key={CANARY}"):
                    assert request("GET", path) == (404, "")
                assert request(CANARY, "/internal/metrics") == (501, "")
                generate.assert_not_called()
                assert request("GET", "/internal/metrics") == (503, "")
            with patch.object(server, "scrape", side_effect=lambda: generate_latest(metrics_registry())), patch(
                "config.metrics._database_metrics", return_value=[],
            ), patch(
                "config.metrics.probe_celery", return_value={"queue_depth": 3},
            ):
                status, output = request("GET", f"/internal/metrics?key={CANARY}")
            assert status == 200
            assert samples(output)["openzev_celery_queue_depth",] == 3
        finally:
            server.shutdown()
            thread.join()
    assert CANARY not in capsys.readouterr().err


def test_stalled_collection_is_killed_and_next_scrape_succeeds():
    with MetricsServer(("127.0.0.1", 0), "/metrics", partial(bytes, b"ready"), _init_collector) as server:
        # Warm up Django before testing the scrape deadline.
        assert server.scrape() == b"ready"
        server.collect = partial(sleep, 60)
        with patch(f"{SERVER}.SCRAPE_TIMEOUT", 0.2), pytest.raises(TimeoutError):
            server.scrape()
        server.collect = partial(bytes, b"recovered")
        assert server.scrape() == b"recovered"
