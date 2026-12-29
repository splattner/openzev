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
from accounts.mfa import issue_challenge
from accounts.models import UserRole
from audit.models import AuditEvent
from config.logging import SafeFormatter
from config.metrics import metrics_registry
from exports.models import ExportJob
from invoices.models import EmailLog
from metering.models import ImportLog
from metrics_http import MetricsServer
from tariffs.dynamic.models import DynamicTariffSource
from testing.factories import InvoiceFactory
from testing.helpers import authenticate, make_user
from testing.reauth import sensitive

CANARY = "PRIVATE_42"
SERVER = "metrics_http"
SECURITY = "openzev_security_events_last_10m"
SECURITY_HOUR = "openzev_security_events_last_hour"
HOURLY_SIGNALS = {"login_failure", "mfa_failure"}
SIGNALS = {
    "login_failure", "oauth_failure", "mfa_failure", "unresolved_challenge", "reauth_failure",
    "account_recovery", "credential_change", "privileged_change", "access_denied", "passkey_regression",
}


def samples(output):
    assert CANARY not in output
    result = {}
    for family in text_string_to_metric_families(output):
        for sample in family.samples:
            if sample.name in (SECURITY, SECURITY_HOUR):
                assert set(sample.labels) == {"signal"}
                assert sample.labels["signal"] in (SIGNALS if sample.name == SECURITY else HOURLY_SIGNALS)
                result[sample.name, sample.labels["signal"]] = sample.value
                continue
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
    assert all(empty[SECURITY, signal] == 0 for signal in SIGNALS)
    assert all(empty[SECURITY_HOUR, signal] == 0 for signal in HOURLY_SIGNALS)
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
def test_security_gauges_classify_only_recent_audit_decisions(django_assert_num_queries):
    now = timezone.now()
    private = "synthetic@example.invalid"

    def event(action, status, category="auth", *, at=now, target="", reason=CANARY, metadata=None, changes=None):
        row = AuditEvent.objects.create(
            action_category=category, action_type=action, status=status, summary=CANARY, reason=CANARY,
            target_display=private, request_id=CANARY, ip_address="192.0.2.11", user_agent=CANARY,
            target_id=target, metadata_json={"token_prefix": CANARY, "reason": reason} if metadata is None else metadata,
            changes_json={"field": CANARY} if changes is None else changes,
        )
        AuditEvent.objects.filter(pk=row.pk).update(created_at=at)

    cutoff = now - timedelta(minutes=10)
    event("auth.login_failed", "failed", at=cutoff + timedelta(microseconds=1))
    event("auth.login_failed", "failed", at=now - timedelta(hours=1))
    event("auth.login_failed", "failed", at=now - timedelta(hours=1) + timedelta(microseconds=1))
    event("oauth.login_failed", "failed")
    event("oauth.login_failed", "denied")
    event("auth.mfa.challenge_failed", "failed")
    event("auth.mfa.challenge_failed", "failed", reason="expired_challenge")
    event("auth.mfa.challenge_failed", "failed", target=CANARY)
    event("auth.mfa.challenge_failed", "failed", target=CANARY, at=cutoff)
    event("auth.mfa.challenge_failed", "failed", target=CANARY, at=now - timedelta(hours=1))
    event("auth.email_change.failed", "failed", reason="bad_password")
    event("auth.passkey.sign_count_regression", "denied")
    for action in ("auth.mfa.reset", "auth.mfa.recovery_used", "auth.password.recovered"):
        event(action, "success")
    event("user.create", "success", metadata={"role": "admin"})
    event("user.update", "success", changes={"role": {"before": "user", "after": "admin"}})
    event("app_settings.update", "success", "governance", changes={"mfa_required": {"before": True, "after": False}})
    event("app_settings.update", "success", "governance", changes={"mfa_grace_period_days": {"after": 30}})
    for action in ("oauth_provider.create", "oauth_provider.update", "oauth_provider.delete"):
        event(action, "success", "governance")
    event("oauth_provider.update", "success", "governance", changes={}, metadata={"client_secret_rotated": True})
    for action in (
        "auth.mfa.enrolled", "auth.passkey.registered", "auth.mfa.removed", "auth.passkey.removed",
        "auth.mfa.recovery_regenerated", "password.change", "password.reset", "password.set_initial",
        "auth.email_change.confirmed", "oauth.link", "oauth.unlink", "api_key.create", "api_key.revoke",
        "analytics_token.create", "analytics_token.revoke", "price_feed_token.create", "price_feed_token.revoke",
    ):
        event(action, "success")
    event("impersonation.issue_token", "denied")
    event("password.reset", "denied")
    event("participant_onboarding.consumed", "denied")
    event("participant.link_account", "denied", "participant")
    event("participant.unlink_account", "denied", "participant")
    event("zev_access.grant", "denied", "governance")
    event("mcp.tool.call", "denied", "system")
    event("import.upload", "denied", "import")
    event("import.preview_csv", "denied", "import")

    # The ten-minute boundary is still inside the hourly login window.
    event("auth.login_failed", "failed", at=cutoff)
    event("auth.login_failed", "failed", at=now + timedelta(seconds=1))
    event("auth.mfa.challenge_failed", "failed", target=CANARY, at=now + timedelta(seconds=1))
    for _ in range(2):
        event("auth.email_change.failed", "failed", reason="mail_failed")
    event("auth.email_change.failed", "failed", metadata={})
    event("auth.email_change.failed", "failed", reason=None)
    event("auth.email_change.failed", "denied", reason="address_in_use")
    event("user.create", "success", metadata={"role": "user"})
    event("user.update", "success", changes={"role": {"before": "admin", "after": "user"}})
    event("app_settings.update", "success", "governance", changes={"date_format_short": {"after": "d.m.Y"}})
    event("oauth_provider.update", "failed", "governance")
    event("oauth_provider.update", "success", "governance", changes={}, metadata={"client_secret_rotated": False})
    event("user.delete", "denied")
    event("import.upload", "failed", "import")
    event("auth.mfa.enrolment_required", "denied")
    event("auth.mfa.reset", "failed")
    event("auth.mfa.challenge_failed", "success")
    event("auth.login_failed", "failed", "invoice")
    event("invoice.delete", "denied", "invoice")
    event("participant.link_account", "success", "participant")
    event("participant.send_onboarding_link", "denied", "participant")
    event("password.reset_requested", "success")
    event(CANARY, "failed")

    with (
        patch("config.metrics.probe_celery", return_value={}),
        patch("config.metrics.timezone.now", return_value=now),
        django_assert_num_queries(6),
    ):
        output = generate_latest(metrics_registry()).decode()
    assert private not in output and "192.0.2.11" not in output and "bad_password" not in output
    values = samples(output)
    assert {key[1]: value for key, value in values.items() if key[0] == SECURITY} == {
        "login_failure": 1, "oauth_failure": 2, "mfa_failure": 1, "unresolved_challenge": 2, "reauth_failure": 1,
        "passkey_regression": 1, "account_recovery": 3, "credential_change": 16, "privileged_change": 8,
        "access_denied": 9,
    }
    assert values[SECURITY_HOUR, "mfa_failure"] == 2
    assert values[SECURITY_HOUR, "login_failure"] == 3
    assert values["openzev_audit_events_last_hour", "denied"] == 16


@pytest.mark.django_db
def test_security_gauges_follow_account_audit_writers(api_client):
    user = make_user("security_metrics")
    login = api_client.post("/api/v1/auth/token/", {"email": user.email, "password": "incorrect"}, format="json")
    assert login.status_code == 401
    challenge = api_client.post("/api/v1/auth/token/mfa/", {"mfa_token": issue_challenge(user), "code": "000000"}, format="json")
    assert challenge.status_code == 400
    authenticate(api_client, user)
    change = api_client.post("/api/v1/auth/me/email-change/", {
        "new_email": "synthetic@example.org", "current_password": "incorrect",
    })
    assert change.data["code"] == "bad_password"
    authenticate(api_client, make_user("security_metrics_admin", UserRole.ADMIN))
    promotion = sensitive(api_client, f"/api/v1/auth/users/{user.pk}/", {"role": "admin"}, method="patch")
    assert promotion.status_code == 200
    with patch("accounts.management.commands.recover_password.getpass", return_value="Synthetic-Recovery-42!"):
        call_command("recover_password", user.username)

    with patch("config.metrics.probe_celery", return_value={}):
        values = samples(generate_latest(metrics_registry()).decode())
    for signal in ("login_failure", "mfa_failure", "reauth_failure", "privileged_change", "account_recovery"):
        assert values[SECURITY, signal] == 1
    assert values[SECURITY, "unresolved_challenge"] == 0
    assert all(values[SECURITY_HOUR, signal] == 1 for signal in HOURLY_SIGNALS)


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
    assert all((SECURITY, signal) not in values for signal in SIGNALS)
    assert all((SECURITY_HOUR, signal) not in values for signal in HOURLY_SIGNALS)
    assert ("openzev_invoice_emails", "failed") not in values
    assert values["openzev_celery_workers_responding",] == 0
    assert values["openzev_metrics_collection_success", "queue_depth"] == 0
    assert ("openzev_celery_queue_depth",) not in values
    with patch("config.metrics.probe_celery", side_effect=RuntimeError(CANARY)):
        values = samples(generate_latest(registry).decode())
    assert values["openzev_metrics_collection_success", "database"] == 1
    assert all(values[SECURITY, signal] == 0 for signal in SIGNALS)
    assert all(values[SECURITY_HOUR, signal] == 0 for signal in HOURLY_SIGNALS)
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
