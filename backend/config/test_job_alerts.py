"""Drive the real Celery trace and store all outgoing mail in Django's outbox."""

from datetime import timedelta
from decimal import Decimal
from itertools import cycle
from time import time
from unittest.mock import patch
from uuid import uuid4

import pytest
from billiard.exceptions import WorkerLostError
from celery import signals
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.tasks import send_security_notification
from audit.models import AuditEvent, AuditEventStatus
from backups import tasks as backups
from backups.models import BackupDestination, BackupJob, BackupJobStatus, RestoreJob
from backups.restore_zev import RestoreRefused
from backups.storage import DestinationError
from config import job_alerts
from config.celery import app, worker_ready
from config.log_context import current_context
from config.logging import Event
from exports.exporters import ExportNotPossibleError, ExportRenderError
from exports.models import ExportJob, ExportJobStatus, ExportType
from exports.tasks import run_export_job, sweep_export_jobs
from inbox.models import DocumentKind
from inbox.services import deliver
from inbox.tasks import send_document_email_task
from invoices.models import Credit, CreditKind, EmailLog, InvoicePdfStatus, InvoiceStatus
from invoices.tasks import (
    generate_credit_pdf_task, generate_invoice_pdf_task, generate_zev_invoices_task, send_invoice_email_task,
)
from invoices.workflow import InvoicePaymentError
from tariffs.dynamic.models import DynamicTariffSource, FetchStatus
from tariffs.dynamic.storage import BilledPriceChanged, PriceIntervalConflict, PriceSeriesConflict
from tariffs.dynamic.vse_v1 import PricePoint
from tariffs.importers.remote import TariffFetchError
from tariffs.tasks import fetch_dynamic_prices
from testing.factories import InvoiceFactory

OPERATOR = "ops@example.org"
SECRET = "private-tenant-password"


@pytest.fixture
def alerts(settings, mailoutbox):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.JOB_FAILURE_ALERT_EMAIL = OPERATOR
    cache.clear()
    yield mailoutbox
    cache.clear()


def test_off_by_default_without_cache_or_broker(settings, mailoutbox):
    assert not settings.JOB_FAILURE_ALERT_EMAIL
    with (
        patch.object(backups, "execute_backup_job", side_effect=RuntimeError(SECRET)),
        patch.object(job_alerts, "cache") as alert_cache,
        patch.object(job_alerts.send_job_alert, "apply_async") as enqueue,
    ):
        assert backups.run_backup_job.apply(args=[SECRET], throw=False).failed()
        assert not alert_cache.mock_calls
        enqueue.assert_not_called()
        assert mailoutbox == []


@pytest.mark.django_db
def test_failed_backup_and_restore_alert_separately_and_keep_audit_and_claims(alerts):
    backup = BackupJob.objects.create()
    restore = RestoreJob.objects.create(target_zev_id=uuid4(), target_zev_name=SECRET, dry_run=False)
    for task, job, action in [
        (backups.run_backup_job, backup, "backup.failed"),
        (backups.run_restore_job, restore, "restore.failed"),
    ]:
        result = task.apply(args=[str(job.pk)], throw=False)
        assert result.failed()
        job.refresh_from_db()
        assert job.status == BackupJobStatus.FAILED
        assert AuditEvent.objects.filter(action_type=action, status=AuditEventStatus.FAILED).exists()
        assert task.apply(args=[str(job.pk)]).get() is None  # lost claim
        message = alerts[-1]
        assert message.recipients() == [OPERATOR]
        assert task.name in message.subject
        assert result.id in message.body
        assert "worker logs" in message.body
        assert not message.attachments
        for private in (str(job.pk), str(result.result), SECRET, str(restore.target_zev_id)):
            assert private not in message.subject + message.body
    assert len(alerts) == 2


@pytest.mark.django_db
def test_restore_conflicts_are_quiet(alerts):
    source = BackupJob.objects.create()
    job = RestoreJob.objects.create(source_backup=source, target_zev_id=uuid4(), dry_run=False)
    plan = {"conflicts": [{"kind": "test", "overridable": True}]}
    with (
        patch.object(backups, "fetch_from_destination", side_effect=lambda dest, name, path: path.touch()),
        patch.object(backups, "restore_zev", side_effect=RestoreRefused(SECRET, plan)),
    ):
        assert backups.run_restore_job.apply(args=[str(job.pk)], throw=False).failed()
    job.refresh_from_db()
    assert job.status == BackupJobStatus.FAILED and job.plan_json == plan
    assert alerts == []


@pytest.mark.django_db
def test_failed_verification_returns_normally_and_only_alerts_the_winning_claim(alerts):
    job = BackupJob.objects.create(status=BackupJobStatus.COMPLETED, verify_started_at=timezone.now())
    with patch.object(backups, "fetch_from_destination", side_effect=DestinationError(SECRET)):
        result = backups.run_verify_job.apply(args=[str(job.pk)])
    assert result.get() == {"ok": False, "message": SECRET}
    assert backups.run_verify_job.apply(args=[str(job.pk)]).get() is None
    job.refresh_from_db()
    assert job.verification_ok is False
    assert len(alerts) == 1
    assert SECRET not in alerts[0].body
    assert result.id in alerts[0].body


@pytest.mark.django_db
def test_stalled_jobs_recovered_in_one_sweep_emit_one_alert(alerts):
    for _ in range(2):
        BackupJob.objects.create(status=BackupJobStatus.RUNNING, started_at=timezone.now() - timedelta(days=2))
    assert len(backups.sweep_backup_artifacts.apply().get()["stalled"]) == 2
    assert not backups.sweep_backup_artifacts.apply().get()["stalled"]
    assert len(alerts) == 1
    assert backups.sweep_backup_artifacts.name in alerts[0].subject


@pytest.mark.django_db
@pytest.mark.parametrize("step", ["expired", "retention"])
def test_backup_deletion_failure_alerts_and_keeps_file_for_next_sweep(alerts, step):
    now = timezone.now()
    destination = BackupDestination.objects.create(name=SECRET, retention_count=1 if step == "retention" else 0)
    old = BackupJob.objects.create(
        destination=destination, status=BackupJobStatus.COMPLETED, completed_at=now - timedelta(days=2),
        archive_name=SECRET, archive_location=SECRET,
        file_expires_at=now - timedelta(days=1) if step == "expired" else None,
    )
    BackupJob.objects.create(destination=destination, status=BackupJobStatus.COMPLETED, completed_at=now)
    with patch("backups.retention.delete_from_destination", side_effect=[DestinationError(SECRET), True]):
        result = backups.sweep_backup_artifacts.apply()
        assert result.get()["errors"] == 1
        old.refresh_from_db()
        assert old.artifact_deleted_at is None
        assert backups.sweep_backup_artifacts.apply().get()[step] == [SECRET]
    assert len(alerts) == 1 and result.id in alerts[0].body and SECRET not in alerts[0].body


@pytest.mark.parametrize("recovery_first", [True, False])
def test_primary_failure_wins_regardless_of_recovery_order(alerts, recovery_first):
    def report_both(job_id):
        recovery = backups.sweep_backup_artifacts.name
        for job in ([recovery, None] if recovery_first else [None, recovery]):
            job_alerts.mark_job_failed(job=job)

    with patch.object(backups, "execute_backup_job", side_effect=report_both):
        backups.run_backup_job.apply(args=[str(uuid4())]).get()
    assert len(alerts) == 1 and backups.run_backup_job.name in alerts[0].subject


@pytest.mark.parametrize("failure", ["InvoiceGenerationContext.build", "generate_invoice"])
def test_isolated_billing_failures_keep_the_task_result_and_audit(participant, alerts, failure):
    with patch(f"invoices.engine.{failure}", side_effect=RuntimeError(SECRET)):
        result = generate_zev_invoices_task.apply(args=[str(participant.zev_id), "2026-01-01", "2026-01-31"])
    assert result.get() is None
    event = AuditEvent.objects.get(action_type="invoice.generate_all")
    assert event.status == AuditEventStatus.FAILED
    assert event.metadata_json["failures"][0]["error"] == SECRET
    assert len(alerts) == 1
    assert result.id in alerts[0].body
    for private in (participant.full_name, str(participant.zev_id), str(participant.pk), SECRET):
        assert private not in alerts[0].subject + alerts[0].body


def test_locked_invoice_and_invalid_payment_data_are_quiet(participant, alerts):
    invoice = InvoiceFactory(zev=participant.zev, participant=participant, status=InvoiceStatus.APPROVED)
    generate_zev_invoices_task.apply(args=[str(participant.zev_id), "2026-01-01", "2026-01-31"]).get()
    assert AuditEvent.objects.get(action_type="invoice.generate_all").status == AuditEventStatus.FAILED
    with patch("invoices.pdf.save_invoice_pdf", side_effect=InvoicePaymentError(SECRET)):
        generate_invoice_pdf_task.apply(args=[str(invoice.pk)]).get()
    invoice.refresh_from_db()
    assert invoice.pdf_status == InvoicePdfStatus.FAILED
    assert alerts == []


@pytest.mark.django_db
def test_pdf_failure_and_following_success_do_not_share_a_marker(alerts):
    invoice = InvoiceFactory()
    with patch("invoices.pdf.save_invoice_pdf", side_effect=[OSError(SECRET), None]):
        generate_invoice_pdf_task.apply(args=[str(invoice.pk)]).get()
        assert len(alerts) == 1
        cache.clear()
        generate_invoice_pdf_task.apply(args=[str(invoice.pk)]).get()
    assert len(alerts) == 1


def test_retry_recovers_silently_then_exhaustion_alerts_only_on_final_attempt(alerts):
    attempts = []

    def fail(*args, **kwargs):
        attempts.append(len(alerts))
        raise TariffFetchError(SECRET)

    with patch("tariffs.tasks.fetch_dynamic_prices_impl", side_effect=[TariffFetchError(SECRET), {"ok": True}]):
        assert fetch_dynamic_prices.apply(args=[SECRET], throw=False).get() == {"ok": True}
    with patch("tariffs.tasks.fetch_dynamic_prices_impl", side_effect=fail):
        result = fetch_dynamic_prices.apply(args=[SECRET], kwargs={"correlation_id": SECRET}, throw=False)
    assert result.failed() and isinstance(result.result, TariffFetchError)
    assert attempts == [0, 0, 0]
    assert len(alerts) == 1
    assert SECRET not in alerts[0].subject + alerts[0].body
    assert current_context.get().fields() == {}


@pytest.mark.django_db
def test_malformed_price_interval_alerts_without_transport_retry(alerts):
    source = DynamicTariffSource.objects.create(label=SECRET, url="https://prices.example.org", tariff_type="grid")
    now = timezone.now()
    with patch("tariffs.dynamic.fetch.fetch_window", return_value=([PricePoint(now, now, Decimal("0.1"))], [])) as fetch:
        result = fetch_dynamic_prices.apply(args=[str(source.pk)], throw=False)
    fetch.assert_called_once()
    source.refresh_from_db()
    assert source.last_fetch_status == FetchStatus.FAILED
    assert isinstance(result.result, PriceSeriesConflict)
    assert len(alerts) == 1 and result.id in alerts[0].body and SECRET not in alerts[0].body


@pytest.mark.django_db
@pytest.mark.parametrize("mixed", [False, True])
def test_only_billed_price_refusals_are_quiet_across_backfill_windows(alerts, mixed):
    source = DynamicTariffSource.objects.create(label=SECRET, url="https://prices.example.org", tariff_type="grid")
    refusals = [BilledPriceChanged(SECRET)]
    if mixed:
        refusals.append(PriceIntervalConflict(SECRET))
    with (
        patch("tariffs.dynamic.fetch.fetch_window", return_value=([], [])),
        patch("tariffs.dynamic.fetch.store_points", side_effect=cycle(refusals)) as store,
    ):
        result = fetch_dynamic_prices.apply(args=[str(source.pk)], kwargs={"backfill": True}, throw=False)
    assert store.call_count > 1 and isinstance(result.result, PriceSeriesConflict)
    assert isinstance(result.result, BilledPriceChanged) == (not mixed)
    assert len(alerts) == int(mixed)


def test_document_skip_and_exhausted_send_both_return_false_but_only_failure_alerts(participant, alerts):
    assert send_document_email_task.apply(args=[str(uuid4())]).get() is False
    document, _ = deliver(
        participant=participant, kind=DocumentKind.OPERATOR, title=SECRET, body=b"%PDF-1.7\n", file_name="n.pdf",
    )
    with patch("inbox.emails.send_document_email", side_effect=OSError(SECRET)) as send:
        result = send_document_email_task.apply(args=[str(document.pk)], throw=False)
    assert send.call_count == 4
    assert result.get() is False
    assert len(alerts) == 1 and result.id in alerts[0].body
    assert SECRET not in alerts[0].body


@pytest.mark.django_db
def test_scheduled_publish_failure_reports_failed_destination_and_alerts(alerts, tmp_path):
    BackupDestination.objects.create(name=SECRET, kind="local", path=tmp_path)
    with patch.object(backups.run_backup_job, "delay", side_effect=OSError(SECRET)):
        result = backups.scheduled_backup.apply()
    assert result.get() == {"failed": [SECRET], "queued": [], "skipped": []}
    assert BackupJob.objects.get().status == BackupJobStatus.FAILED
    assert len(alerts) == 1 and result.id in alerts[0].body and SECRET not in alerts[0].body


@pytest.mark.parametrize("target", [
    "invoices.annual_statement_export.eligible_participant_shares",
    "invoices.annual_statement.generate_annual_statement_pdf",
])
def test_total_statement_export_failure_alerts(participant, alerts, target):
    job = ExportJob.objects.create(
        zev=participant.zev, export_type=ExportType.ANNUAL_STATEMENTS, params={"year": 2026},
    )
    with patch(target, side_effect=RuntimeError(SECRET)) as fail:
        result = run_export_job.apply(args=[str(job.pk)], throw=False)
    fail.assert_called_once()
    assert isinstance(result.result, ExportRenderError)
    job.refresh_from_db()
    assert job.status == ExportJobStatus.FAILED and job.error_code == ""
    assert len(alerts) == 1 and run_export_job.name in alerts[0].subject and SECRET not in alerts[0].body


@pytest.mark.parametrize("stalled", [False, True])
def test_export_refusal_is_quiet_but_preserves_incidental_recovery(zev, alerts, stalled):
    if stalled:
        old = ExportJob.objects.create(
            zev=zev, export_type=ExportType.ANNUAL_STATEMENTS, status=ExportJobStatus.RUNNING,
            started_at=timezone.now() - timedelta(days=2),
        )
    job = ExportJob.objects.create(zev=zev, export_type=ExportType.ANNUAL_STATEMENTS, params={"year": 2026})
    result = run_export_job.apply(args=[str(job.pk)], throw=False)
    assert isinstance(result.result, ExportNotPossibleError)
    if stalled:
        old.refresh_from_db()
        assert old.status == ExportJobStatus.FAILED
        assert len(alerts) == 1 and sweep_export_jobs.name in alerts[0].subject and result.id in alerts[0].body
    else:
        assert alerts == []


def test_expired_personal_export_deletion_alerts_and_retries_cleanup(zev, alerts):
    job = ExportJob.objects.create(
        zev=zev, export_type=ExportType.PARTICIPANT_DATA, status=ExportJobStatus.COMPLETED,
        file_expires_at=timezone.now() - timedelta(minutes=1),
    )
    job.result_file.save(f"{SECRET}.zip", ContentFile(b"expired"))
    name = job.result_file.name
    with patch.object(job.result_file.storage, "delete", side_effect=OSError(SECRET)):
        result = sweep_export_jobs.apply()
    assert result.get() == {"files_deleted": 0, "stale_failed": 0}
    job.refresh_from_db()
    assert job.result_file.name == name and job.result_file.storage.exists(name)
    assert sweep_export_jobs.apply().get()["files_deleted"] == 1
    assert not job.result_file.storage.exists(name)
    assert len(alerts) == 1 and result.id in alerts[0].body and SECRET not in alerts[0].body


def test_unexpected_credit_render_validation_failure_alerts(participant, alerts):
    credit = Credit.objects.create(
        zev=participant.zev, participant=participant, kind=CreditKind.ADJUSTMENT,
        credit_number="CR-1", amount_chf=1, vat_mode=participant.zev.vat_mode,
    )
    with patch("invoices.credit_pdf.save_credit_pdf", side_effect=ValidationError(SECRET)):
        generate_credit_pdf_task.apply(args=[str(credit.pk)]).get()
    credit.refresh_from_db()
    assert credit.pdf_status == InvoicePdfStatus.FAILED
    assert len(alerts) == 1 and generate_credit_pdf_task.name in alerts[0].subject


@pytest.mark.django_db
def test_failed_bookkeeping_after_smtp_alerts_without_resending(alerts):
    invoice = InvoiceFactory(status=InvoiceStatus.APPROVED)
    invoice.pdf_file.save("issued.pdf", ContentFile(b"PDF"))
    with patch("invoices.workflow.record_email_delivery", side_effect=RuntimeError(SECRET)):
        send_invoice_email_task.apply(args=[str(invoice.pk), "recipient@example.org"]).get()
    assert EmailLog.objects.get(invoice=invoice).status == EmailLog.Status.SENT
    assert [mail.to for mail in alerts] == [["recipient@example.org"], [OPERATOR]]
    assert send_invoice_email_task.name in alerts[1].subject and not alerts[1].attachments


def test_security_notice_exhaustion_alerts_once(owner_user, alerts):
    with patch("accounts.notifications.send", side_effect=OSError(SECRET)) as send:
        result = send_security_notification.apply(args=[owner_user.pk, "test", {}], throw=False)
    assert send.call_count == 4 and result.failed()
    assert len(alerts) == 1 and result.id in alerts[0].body


def test_parent_reports_lost_worker_only_once(alerts):
    task_id = str(uuid4())
    for _ in range(2):
        signals.task_failure.send(sender=backups.run_backup_job, task_id=task_id, exception=WorkerLostError(SECRET))
    assert len(alerts) == 1 and task_id in alerts[0].body and SECRET not in alerts[0].body


@pytest.mark.parametrize(("name", "seconds"), [
    (backups.run_backup_job.name, 900),
    (fetch_dynamic_prices.name, 86400),
])
def test_storm_cooldown_resets_for_new_incidents(alerts, name, seconds):
    # Only advance the LocMemCache clock. The worker test exercises real Valkey.
    now = int(time())
    with patch("time.time", return_value=now):
        job_alerts.queue_job_alert(name, str(uuid4()))
    with patch("time.time", return_value=now + seconds - 1):
        for _ in range(10):
            job_alerts.queue_job_alert(name, str(uuid4()))
        assert len(alerts) == 1
    with patch("time.time", return_value=now + seconds + 1):
        job_alerts.queue_job_alert(name, str(uuid4()))
        assert len(alerts) == 2


def test_publish_error_only_reserves_short_backoff(alerts):
    now = int(time())
    name = backups.run_backup_job.name
    with patch("time.time", return_value=now), patch.object(
        job_alerts.send_job_alert, "apply_async", side_effect=OSError(SECRET),
    ) as publish:
        for _ in range(5):
            job_alerts.queue_job_alert(name, str(uuid4()))
        publish.assert_called_once()
    with patch("time.time", return_value=now + 61):
        job_alerts.queue_job_alert(name, str(uuid4()))
        assert len(alerts) == 1


def test_redelivery_does_not_consume_a_new_cooldown(alerts):
    name, task_id, now = backups.run_backup_job.name, str(uuid4()), int(time())
    job_alerts.queue_job_alert(name, task_id)
    with patch("time.time", return_value=now + 901):
        job_alerts.send_job_alert.apply(args=[name, task_id, now]).get()
        job_alerts.queue_job_alert(name, task_id)
        assert len(alerts) == 1
        job_alerts.queue_job_alert(name, str(uuid4()))
        assert len(alerts) == 2


def test_delivery_reservation_expires_after_one_day(alerts):
    name, task_id, now = backups.run_backup_job.name, str(uuid4()), int(time())
    job_alerts.queue_job_alert(name, task_id)
    with patch("time.time", return_value=now + 86401):
        job_alerts.queue_job_alert(name, task_id)
        assert len(alerts) == 2


def test_only_registered_jobs_are_allowed():
    app.autodiscover_tasks(force=True)
    assert job_alerts._ACTIONS.keys() <= app.tasks.keys()
    assert job_alerts.send_job_alert.name not in job_alerts._ACTIONS


def test_alert_task_cannot_trigger_an_alert_via_a_marker(alerts):
    with patch.object(job_alerts.send_job_alert, "apply_async") as publish:
        job_alerts.queue_job_alert(job_alerts.send_job_alert.name, str(uuid4()), handled=backups.run_backup_job.name)
        publish.assert_not_called()


def test_only_reviewed_tasks_and_opaque_references_can_reach_the_mailer(alerts):
    for name in (SECRET, job_alerts.send_job_alert.name, "zev.tasks.warm_building_geocode_cache_task"):
        job_alerts.queue_job_alert(name, str(uuid4()))
        job_alerts.send_job_alert.apply(args=[name, str(uuid4()), int(time())]).get()
    name = backups.run_backup_job.name
    job_alerts.send_job_alert.apply(args=[name, SECRET, int(time())]).get()
    with patch.object(job_alerts.send_job_alert, "apply_async") as enqueue:
        job_alerts.queue_job_alert(name, SECRET, RuntimeError(SECRET))
    assert SECRET not in str(enqueue.call_args)
    assert enqueue.call_args.kwargs["retry"] is False
    assert "expires" not in enqueue.call_args.kwargs
    assert alerts == []


@pytest.mark.parametrize("address", ["", OPERATOR, SECRET, f"{OPERATOR},other@example.org"])
def test_worker_warns_about_invalid_recipient_without_disclosing_it(address, settings, caplog):
    settings.JOB_FAILURE_ALERT_EMAIL = address
    worker_ready()
    warnings = [record for record in caplog.records if record.msg == Event.ALERT_RECIPIENT_INVALID]
    assert len(warnings) == (0 if address in ("", OPERATOR) else 1)
    assert SECRET not in caplog.text and OPERATOR not in caplog.text


def test_recipient_rechecked_at_delivery(alerts, settings):
    args = [backups.run_backup_job.name, str(uuid4()), int(time())]
    settings.JOB_FAILURE_ALERT_EMAIL = ""
    job_alerts.send_job_alert.apply(args=args).get()
    settings.JOB_FAILURE_ALERT_EMAIL = OPERATOR + "\r\nBcc: other@example.org"
    result = job_alerts.send_job_alert.apply(args=args, throw=False)
    assert isinstance(result.result, job_alerts.AlertDeliveryError)
    assert alerts == []


@pytest.mark.parametrize("outcome", [0, OSError(SECRET)])
def test_delivery_failure_is_sanitized_counted_and_not_replayed(alerts, outcome):
    args = [backups.run_backup_job.name, str(uuid4()), int(time())]
    with patch("config.job_alerts.EmailMessage.send", side_effect=[outcome]) as send:
        result = job_alerts.send_job_alert.apply(args=args, throw=False)
        job_alerts.send_job_alert.apply(args=args).get()
    assert result.failed() and isinstance(result.result, job_alerts.AlertDeliveryError)
    assert SECRET not in result.traceback
    send.assert_called_once()
    assert alerts == []


@pytest.mark.parametrize("broken", ["cache.add", "send_job_alert.apply_async", "EmailMessage.send"])
def test_alert_failure_cannot_replace_the_job_error_or_observability(alerts, broken, caplog):
    with (
        patch.object(backups, "execute_backup_job", side_effect=DestinationError("original")),
        patch(f"config.job_alerts.{broken}", side_effect=OSError(SECRET)),
        patch("config.celery.record_attempt") as metric,
    ):
        result = backups.run_backup_job.apply(args=[str(uuid4())], throw=False)
    assert result.failed() and isinstance(result.result, DestinationError) and str(result.result) == "original"
    assert any(call.args[0].name == backups.run_backup_job.name and call.args[1] == "FAILURE"
               for call in metric.call_args_list)
    assert current_context.get().fields() == {}
    errors = [record for record in caplog.records if record.name == job_alerts.__name__]
    expected = Event.ALERT_DELIVERY_FAILED if broken == "EmailMessage.send" else Event.ALERT_QUEUE_FAILED
    assert [record.msg for record in errors] == [expected]
    assert errors[0].exception_class is OSError
    assert not errors[0].exc_info and SECRET not in errors[0].getMessage()
    assert alerts == []
