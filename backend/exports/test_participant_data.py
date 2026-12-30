"""Regression cases for disclosure of exactly one membership (#794)."""

import csv
import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone as tz
from unittest import skipUnless
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.db import connection
from django.http import Http404
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.api_keys import KEY_NAMESPACE
from accounts.models import UserRole
from analytics.models import TOKEN_NAMESPACE
from audit.models import AuditEvent
from config.urls import serve_dev_media
from inbox.models import DeliveredDocument, DocumentKind
from inbox.producers import deliver_credit_document, deliver_invoice_document
from inbox.services import deliver
from invoices.models import (
    BankTransaction, ContractIssue, Credit, CreditApplication, EmailLog, InvoiceAccessToken, InvoiceItem,
    InvoiceStatus, Payment,
)
from invoices.pdf_origin import rendered_pdf_name
from invoices.test_helpers import make_invoice, make_participant, make_zev
from metering.models import PUSH_TOKEN_NAMESPACE, MeterReading
from tariffs.models import PRICE_FEED_NAMESPACE
from testing.helpers import authenticate, make_user
from zev.models import MeteringPoint, MeteringPointAssignment, Participant, ZevAccessRole

from .exporters import ExportNotPossibleError, ExportResult, render_export
from .models import ExportJob, ExportJobStatus
from .participant_data import _CREDENTIAL
from .tasks import execute_export_job, sweep_export_jobs_impl

JOBS = "/api/v1/exports/jobs/"


class ParticipantDataTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.manager = make_user("manager")
        self.zev = make_zev(self.manager)
        self.account = make_user("shared_account")
        self.member = make_participant(self.zev, self.account)
        self.other = Participant.objects.create(
            zev=self.zev, party=self.member.party, user=self.account,
            valid_from=date(2026, 2, 1), notes="other participation",
        )
        authenticate(self.client, self.manager)

    def request_job(self, member=None):
        return self.client.post(JOBS, {
            "export_type": "participant_data", "zev_id": str(self.zev.pk),
            "params": {"participant_id": str((member or self.member).pk)},
        }, format="json")

    def queue(self, member=None):
        response = self.request_job(member)
        self.assertEqual(response.status_code, 202, response.data)
        return ExportJob.objects.get(pk=response.data["job"]["id"])

    def complete(self, member=None):
        job = self.queue(member)
        execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual(job.status, ExportJobStatus.COMPLETED)
        return job

    def end_membership(self):
        self.member.valid_from = date(2025, 1, 1)
        self.member.valid_to = date(2025, 1, 31)
        self.member.save(update_fields=["valid_from", "valid_to"])

    def anonymize(self):
        response = self.client.post(
            f"/api/v1/zev/participants/{self.member.pk}/anonymize/",
            {"confirm_name": self.member.full_name}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def archive(self):
        job = self.complete()
        response = self.client.get(f"{JOBS}{job.pk}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"participant-data-{self.member.pk}.zip", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
            return {name: archive.read(name) for name in archive.namelist()}

    def downgrade(self):
        self.zev.access_grants.filter(user=self.manager).update(role=ZevAccessRole.VIEWER)

    def test_requires_one_membership_in_the_named_community(self):
        foreign = make_participant(make_zev(None, "Elsewhere"))
        for params in ({}, {"participant_id": "bad"}, {"participant_id": [str(self.member.pk)]},
                       {"participant_id": str(self.member.pk), "all": True}, {"participant_id": str(foreign.pk)}):
            response = self.client.post(JOBS, {
                "export_type": "participant_data", "zev_id": str(self.zev.pk), "params": params,
            }, format="json")
            self.assertEqual(response.status_code, 400)

    def test_participant_cannot_request_their_own_export(self):
        authenticate(self.client, self.account)
        self.assertEqual(self.request_job().status_code, 403)
        self.assertFalse(ExportJob.objects.exists())

    def test_admin_jobs_are_deduplicated_per_membership_and_visible_only_to_requester(self):
        authenticate(self.client, make_user("admin", UserRole.ADMIN))
        job = self.queue()
        self.assertEqual(self.queue(), job)
        self.assertEqual(job.participant_id, self.member.pk)
        self.assertNotEqual(self.queue(self.other), job)
        self.assertEqual(self.client.get(JOBS, {
            "participant_id": str(self.member.pk), "limit": 1,
        }).data[0]["id"], str(job.pk))
        self.assertEqual(self.client.get(JOBS, {"participant_id": "bad"}).status_code, 400)
        authenticate(self.client, self.manager)
        self.assertEqual(self.client.get(JOBS).data, [])
        for suffix in ("", "download/"):
            self.assertEqual(self.client.get(f"{JOBS}{job.pk}/{suffix}").status_code, 404)

    def test_downgrade_hides_jobs_and_preserves_viewer_annual_statements(self):
        done = self.complete()
        queued = self.queue()
        self.downgrade()
        self.assertEqual(self.request_job().status_code, 403)
        self.assertEqual(self.client.get(JOBS).data, [])
        self.assertEqual(self.client.get(JOBS, {
            "export_type": "participant_data", "participant_id": str(self.member.pk), "limit": 1,
        }).data, [])
        for suffix in ("", "download/"):
            self.assertEqual(self.client.get(f"{JOBS}{done.pk}/{suffix}").status_code, 403)
        with patch("exports.tasks.render_export") as render, self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(queued.pk))
        render.assert_not_called()
        queued.refresh_from_db()
        self.assertEqual(queued.status, ExportJobStatus.FAILED)
        annual = self.client.post(JOBS, {
            "export_type": "annual_statements", "zev_id": str(self.zev.pk), "params": {"year": 2026},
        }, format="json")
        self.assertEqual(annual.status_code, 202)
        pk = annual.data["job"]["id"]
        with patch("exports.tasks.render_export", return_value=ExportResult(b"zip", 1, [])):
            execute_export_job(pk)
        self.assertEqual([row["id"] for row in self.client.get(JOBS).data], [pk])
        self.assertEqual(self.client.get(f"{JOBS}{pk}/").status_code, 200)
        self.assertEqual(b"".join(self.client.get(f"{JOBS}{pk}/download/").streaming_content), b"zip")

    def test_authority_lost_during_generation_discards_artifact(self):
        job = self.queue()

        def render(_job):
            self.downgrade()
            return ExportResult(b"zip", 1, [])

        with patch("exports.tasks.render_export", side_effect=render), self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual(job.status, ExportJobStatus.FAILED)
        self.assertFalse(job.result_file)
        self.assertEqual(job.error_code, "access_lost")
        self.assertEqual(job.error_message, "This participant export is no longer available.")
        self.assertFalse(job.result_file.storage.exists(f"exports/participant_data-{job.pk}.zip"))

    def test_inactive_or_deleted_requester_cannot_generate(self):
        job = self.queue()
        second = self.queue(self.other)
        self.manager.is_active = False
        self.manager.save(update_fields=["is_active"])
        with self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        self.manager.delete()
        with self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(second.pk))

    def test_disabled_community_is_admin_only(self):
        job = self.complete()
        self.zev.disabled_at = timezone.now()
        self.zev.save(update_fields=["disabled_at"])
        self.assertEqual(self.request_job().status_code, 403)
        self.assertEqual(self.client.get(JOBS).data, [])
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/download/").status_code, 403)
        authenticate(self.client, make_user("admin", UserRole.ADMIN))
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/download/").status_code, 404)
        self.complete()

    def test_deleted_member_and_mismatched_party_sever_every_path(self):
        job = self.complete()
        queued = self.queue()
        foreign = make_participant(make_zev(None, "Foreign"))
        Participant.objects.filter(pk=self.member.pk).update(party=foreign.party)
        response = self.request_job()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "participant_unavailable")
        self.assertEqual(self.client.get(JOBS).data, [])
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/").status_code, 404)
        self.member.delete()
        self.assertEqual(self.client.get(JOBS).data, [])
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/download/").status_code, 404)
        with self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(queued.pk))

    def test_anonymization_preserves_other_exports_and_invoice_pdfs(self):
        self.end_membership()
        invoice = make_invoice(self.zev, self.member, InvoiceStatus.PAID, (self.member.valid_from, self.member.valid_to))
        invoice.pdf_file.save("kept.pdf", ContentFile(b"%PDF-original"))
        # Same party, login and community. These two jobs must remain downloadable.
        other = self.complete(self.other)
        annual = self.client.post(JOBS, {
            "export_type": "annual_statements", "zev_id": str(self.zev.pk), "params": {"year": 2025},
        }, format="json").data["job"]["id"]
        with patch("exports.tasks.render_export", return_value=ExportResult(b"annual", 1, [])):
            execute_export_job(annual)
        self.complete()  # The newest job must disappear before applying the list limit.
        with self.captureOnCommitCallbacks(execute=True):
            self.anonymize()
        self.assertEqual([job["id"] for job in self.client.get(JOBS, {"limit": 2}).data], [annual, str(other.pk)])
        for pk in (annual, other.pk):
            self.assertTrue(b"".join(self.client.get(f"{JOBS}{pk}/download/").streaming_content))
        invoice.refresh_from_db()
        with invoice.pdf_file.open("rb") as original:
            self.assertEqual(original.read(), b"%PDF-original")

    def test_anonymization_revokes_personal_jobs_for_all_requesters(self):
        self.end_membership()
        done = self.complete()
        queued = self.queue()
        admin = make_user("export_admin", UserRole.ADMIN)
        authenticate(self.client, admin)
        admin_done = self.complete()
        admin_queued = self.queue()

        with self.captureOnCommitCallbacks(execute=True):
            result = self.anonymize()
            self.assertEqual(result["participant_exports_revoked"], 4)
            event = AuditEvent.objects.get(action_type="participant.anonymize")
            self.assertEqual(event.metadata_json["participant_exports_revoked"], 4)
            for job in (done, admin_done):
                job.refresh_from_db()
                self.assertTrue(job.expired)
                self.assertTrue(job.result_file.storage.exists(job.result_file.name))

        for actor, ready, pending in ((admin, admin_done, admin_queued), (self.manager, done, queued)):
            authenticate(self.client, actor)
            response = self.request_job()
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data["code"], "participant_unavailable")
            self.assertEqual(self.client.get(JOBS, {"participant_id": str(self.member.pk), "limit": 1}).data, [])
            for job in (ready, pending):
                self.assertEqual(self.client.get(f"{JOBS}{job.pk}/").status_code, 404)
                self.assertEqual(self.client.get(f"{JOBS}{job.pk}/download/").status_code, 404)
                self.assertEqual(self.client.head(f"{JOBS}{job.pk}/download/").status_code, 404)
            self.assertFalse(ready.result_file.storage.exists(ready.result_file.name))
            ready.refresh_from_db()
            self.assertFalse(ready.result_file)
            pending.refresh_from_db()
            self.assertEqual((pending.status, pending.error_code), (ExportJobStatus.FAILED, "access_lost"))
            with patch("exports.tasks.render_export") as render:
                self.assertIsNone(execute_export_job(str(pending.pk)))
                render.assert_not_called()
        self.assertFalse(AuditEvent.objects.filter(action_type="participant_data_export.downloaded").exists())

    def test_deferred_enqueue_failure_preserves_revocation(self):
        self.end_membership()
        with patch("exports.tasks.run_export_job.delay", side_effect=RuntimeError("broker down")) as delay:
            with self.captureOnCommitCallbacks(execute=True):
                job = self.queue()
                self.anonymize()
        delay.assert_called_once_with(str(job.pk))
        job.refresh_from_db()
        self.assertEqual((job.status, job.error_code), (ExportJobStatus.FAILED, "access_lost"))
        self.assertFalse(AuditEvent.objects.filter(action_type="participant_data_export.failed").exists())

    def test_anonymization_rollback_keeps_file_and_pending_job(self):
        self.end_membership()
        done = self.complete()
        queued = self.queue()
        with self.captureOnCommitCallbacks(execute=True):
            with patch("zev.views.record_audit_event", side_effect=RuntimeError), self.assertRaises(RuntimeError):
                self.anonymize()
        queued.refresh_from_db()
        self.assertEqual(queued.status, ExportJobStatus.QUEUED)
        self.assertEqual(self.queue(), queued)
        response = self.client.get(f"{JOBS}{done.pk}/download/")
        self.assertTrue(b"".join(response.streaming_content))

    def test_sweep_retries_failed_deletion_without_restoring_access(self):
        self.end_membership()
        job = self.complete()
        name = job.result_file.name
        with patch.object(job.result_file.storage, "delete", side_effect=OSError), self.captureOnCommitCallbacks(execute=True):
            self.anonymize()
        job.refresh_from_db()
        self.assertTrue(job.expired)
        self.assertEqual(job.result_file.name, name)
        self.assertTrue(job.result_file.storage.exists(name))
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/download/").status_code, 404)
        sweep_export_jobs_impl()
        self.assertFalse(job.result_file.storage.exists(name))

    def test_anonymization_between_authorization_and_snapshot_refuses_render(self):
        self.end_membership()
        job = self.queue()
        self.anonymize()
        with self.assertRaises(ExportNotPossibleError) as refused:
            render_export(job)
        self.assertEqual(refused.exception.code, "participant_unavailable")

    def test_anonymization_during_render_discards_late_zip_and_stops_redelivery(self):
        self.end_membership()
        job = self.queue()

        def render(_job):
            result = self.anonymize()
            self.assertEqual(result["participant_exports_revoked"], 1)
            return ExportResult(b"late", 1, [])

        with patch("exports.tasks.render_export", side_effect=render), self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual((job.status, job.error_code), (ExportJobStatus.FAILED, "access_lost"))
        self.assertFalse(job.result_file)
        self.assertFalse(job.result_file.storage.exists(f"exports/participant_data-{job.pk}.zip"))
        self.assertFalse(AuditEvent.objects.filter(action_type="participant_data_export.completed").exists())
        self.assertIsNone(execute_export_job(str(job.pk)))

    def test_params_cannot_relabel_an_existing_export(self):
        job = self.complete()
        ExportJob.objects.filter(pk=job.pk).update(params={"participant_id": str(self.other.pk)})
        self.assertEqual(self.client.get(JOBS).data, [])
        for member in (self.member, self.other):
            self.assertEqual(self.client.get(JOBS, {"participant_id": str(member.pk), "limit": 1}).data, [])
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/download/").status_code, 404)

    def test_expiry_missing_file_and_development_media(self):
        job = self.complete()
        with self.assertRaises(Http404):
            serve_dev_media(None, "subfolder/../" + job.result_file.name)
        url = f"{JOBS}{job.pk}/download/"
        for expiry in (None, timezone.now() - timedelta(seconds=1)):
            ExportJob.objects.filter(pk=job.pk).update(file_expires_at=expiry)
            self.assertTrue(self.client.get(f"{JOBS}{job.pk}/").data["expired"])
            self.assertEqual(self.client.get(url).status_code, 410)
        sweep_export_jobs_impl()
        self.assertFalse(job.result_file.storage.exists(job.result_file.name))
        new_job = self.complete()
        new_job.result_file.storage.delete(new_job.result_file.name)
        self.assertEqual(self.client.get(f"{JOBS}{new_job.pk}/download/").status_code, 410)

    def test_readings_follow_personal_windows_across_moves_and_dst(self):
        point = MeteringPoint.objects.create(zev=self.zev, meter_id="../Meter A")
        self.member.valid_to = date(2026, 10, 25)
        self.member.save(update_fields=["valid_to"])
        for holder, start, end, mode in (
            (self.member, date(2026, 3, 29), date(2026, 3, 29), "personal"),
            (self.other, date(2026, 3, 30), date(2026, 8, 1), "personal"),
            (self.member, date(2026, 9, 1), date(2026, 9, 30), "community"),
            (self.member, date(2026, 10, 25), None, "personal"),
        ):
            MeteringPointAssignment.objects.create(
                metering_point=point, participant=holder, valid_from=start, valid_to=end, allocation_mode=mode,
            )
        for index, stamp in enumerate((
            "03-28T22:45", "03-28T23:00", "03-29T21:45", "03-29T22:00",
            "08-15T11:00", "09-06T12:00", "10-24T22:00", "10-25T00:15",
            "10-25T01:15", "10-25T22:45", "10-25T23:00",
        )):
            MeterReading.objects.create(
                metering_point=point, timestamp=datetime.fromisoformat("2026-" + stamp).replace(tzinfo=tz.utc),
                energy_kwh=index, source_document_id="private-provenance",
            )
        files = self.archive()
        self.assertEqual(len(json.loads(files["assignments.json"])), 3)
        self.assertEqual(len(json.loads(files["metering_points.json"])), 1)
        rows = list(csv.DictReader(io.StringIO(files["readings.csv"].decode())))
        # Both autumn 02:15 readings belong to the same civil day.
        self.assertEqual([row["timestamp"][5:16] for row in rows], [
            "03-28T23:00", "03-29T21:45",
            "10-24T22:00", "10-25T00:15", "10-25T01:15", "10-25T22:45",
        ])
        self.assertNotIn(b"private-provenance", files["readings.csv"])
        self.assertTrue(all(".." not in name for name in files))

    def test_overlapping_holders_fail_closed(self):
        point = MeteringPoint.objects.create(zev=self.zev, meter_id="meter")
        MeteringPointAssignment.objects.bulk_create([
            MeteringPointAssignment(metering_point=point, participant=holder, valid_from=date(2026, 2, 1))
            for holder in (self.member, self.other)
        ])
        job = self.queue()
        with self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertFalse(job.result_file)
        self.assertEqual(job.error_code, "overlap")

    def _final_half_hour(self, minute):
        point = MeteringPoint.objects.create(zev=self.zev, meter_id="half-hour")
        MeteringPointAssignment.objects.create(
            metering_point=point, participant=self.member, valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 5),
        )
        MeterReading.objects.create(
            metering_point=point, timestamp=datetime(2026, 1, 5, 22, minute, tzinfo=tz.utc),
            energy_kwh=2, resolution="30min",
        )

    def test_half_hour_ending_at_assignment_boundary_is_exported(self):
        self._final_half_hour(30)
        rows = list(csv.DictReader(io.StringIO(self.archive()["readings.csv"].decode())))
        self.assertEqual([row["resolution"] for row in rows], ["30min"])

    def test_half_hour_straddling_assignment_boundary_is_withheld(self):
        self._final_half_hour(45)
        job = self.queue()
        with self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual(job.error_code, "invalid_reading")
        self.assertFalse(job.result_file)

    def test_invalid_daily_timestamp_explains_why_the_job_stopped(self):
        point = MeteringPoint.objects.create(zev=self.zev, meter_id="meter")
        MeteringPointAssignment.objects.create(
            metering_point=point, participant=self.member, valid_from=date(2026, 1, 1), allocation_mode="personal",
        )
        MeterReading.objects.create(
            metering_point=point, timestamp=datetime(2026, 1, 5, 12, tzinfo=tz.utc), energy_kwh=1, resolution="daily",
        )
        job = self.queue()
        with self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        self.assertEqual(self.client.get(f"{JOBS}{job.pk}/").data["error_code"], "invalid_reading")

    def test_invoice_and_inbox_originals_are_independent_and_email_logs_are_scoped(self):
        invoice = make_invoice(self.zev, self.member)
        invoice.recipient = {
            "party": str(self.member.party_id), "email": "previous@example.com",
            "name": {"secret": "private"}, "other": "private",
        }
        invoice.issuer = {"iban": "private"}
        original = b"%PDF-delivered"
        invoice.pdf_file.save(rendered_pdf_name(invoice.pk, original), ContentFile(original))
        delivered, _ = deliver_invoice_document(invoice, original, user=self.manager)
        current = b"%PDF-current"
        invoice.pdf_file.save(rendered_pdf_name(invoice.pk, current), ContentFile(current))
        invoice.invoice_number = "../invoice"
        invoice.save(update_fields=["invoice_number"])
        InvoiceItem.objects.create(invoice=invoice, item_type="fee", description="Member fee")
        Payment.objects.create(invoice=invoice, amount_chf=5, paid_on=date(2026, 3, 1), note="private", created_by=self.manager)
        other_invoice = make_invoice(self.zev, self.other)
        InvoiceItem.objects.create(invoice=other_invoice, item_type="fee", description="private")
        for source, email in (
            (invoice, self.member.email.upper()), (invoice, "previous@example.com"),
            (invoice, "private@example.com"), (other_invoice, self.member.email),
        ):
            EmailLog.objects.create(invoice=source, recipient=email, subject="private", error_message="private")
        with patch("invoices.pdf.generate_pdf") as generate:
            files = self.archive()
        generate.assert_not_called()
        self.assertEqual(files[f"invoices/{invoice.pk}.pdf"], b"%PDF-current")
        self.assertEqual(files[f"documents/{delivered.pk}.pdf"], b"%PDF-delivered")
        self.assertEqual(json.loads(files["invoice_items.json"])[0]["description"], "Member fee")
        self.assertEqual(len(json.loads(files["payments.json"])), 1)
        self.assertEqual(len(json.loads(files["email_logs.json"])), 2)
        self.assertNotIn(b"private", b"".join(files.values()))
        self.assertEqual(json.loads(files["manifest.json"])["redactions"][0]["field"], "recipient.name")

    def test_contract_references_cannot_cross_memberships(self):
        issue = ContractIssue.objects.create(
            participant=self.member, version=1, document_number="../contract", language="de",
            pdf=b"%PDF-signed", context_hash="private", issued_by=self.manager,
        )
        deliver(participant=self.member, kind=DocumentKind.CONTRACT, title="private", contract_issue=issue)
        other_issue = ContractIssue.objects.create(
            participant=self.other, version=1, document_number="private", language="de", pdf=b"%PDF-private",
        )
        DeliveredDocument.objects.create(
            participant=self.member, kind=DocumentKind.CONTRACT, title="private", contract_issue=other_issue,
        )
        files = self.archive()
        self.assertEqual(files[f"contracts/{issue.pk}.pdf"], b"%PDF-signed")
        self.assertEqual(len(json.loads(files["documents.json"])), 1)
        self.assertNotIn(b"private", b"".join(files.values()))

    def test_only_safe_target_side_events_and_membership_details_are_disclosed(self):
        self.member.party.notes = "private"
        self.member.party.save(update_fields=["notes"])
        self.member.notes = "https://example.com/join/private?s=secret"
        self.member.save(update_fields=["notes"])
        for zev, kind, target in (
            (self.zev, "zev.Participant", self.member.pk),
            (self.zev, "zev.Participant", self.other.pk),
            (self.zev, "accounts.User", self.member.pk),
            (make_zev(None, "Another"), "zev.Participant", self.member.pk),
        ):
            AuditEvent.objects.create(
                zev=zev, target_type=kind, target_id=str(target), action_category="participant",
                action_type="participant.update", actor_user=self.account, actor_display="private",
                metadata_json={"participant_id": str(self.member.pk), "other": "private"},
                summary="private", changes_json={"name": "private"}, reason="private", user_agent="private",
            )
        files = self.archive()
        self.assertEqual(len(json.loads(files["audit_events.json"])), 1)
        self.assertTrue(json.loads(files["participant.json"])["account_linked"])
        self.assertTrue(all(".." not in name for name in files))
        combined = b"".join(files.values())
        for text in ("private", str(self.other.pk), self.account.email, self.manager.email):
            self.assertNotIn(text.encode(), combined)
        for action in ("created", "completed", "downloaded"):
            self.assertTrue(AuditEvent.objects.filter(action_type=f"participant_data_export.{action}").exists())

    def test_recipient_conflicts_and_misdirected_credit_copies_do_not_disclose_files(self):
        foreign = make_participant(self.zev, first="Foreign")
        recipient = {"party": str(foreign.party_id), "email": foreign.email}
        invoice = make_invoice(self.zev, self.member)
        invoice.recipient = recipient
        invoice.pdf_file.save("original.pdf", ContentFile(b"%PDF-foreign"))
        EmailLog.objects.create(invoice=invoice, recipient=foreign.email, subject="private")
        deliver(participant=self.member, invoice=invoice, kind=DocumentKind.INVOICE,
                title="Copy", body=b"%PDF-foreign")
        other_invoice = make_invoice(self.zev, foreign)
        for number, member, source, snapshot in (
            ("C1", self.member, invoice, {"party": str(self.member.party_id)}),
            ("C2", self.member, invoice, recipient),
            ("C3", foreign, other_invoice, recipient),
            ("C4", self.member, other_invoice, {}),
        ):
            credit = Credit.objects.create(
                zev=self.zev, participant=member, source_invoice=source, recipient=snapshot,
                credit_number=number, kind="adjustment", amount_chf=1, vat_mode=self.zev.vat_mode, reason="private",
            )
            body = b"%PDF-credit" if number == "C1" else b"%PDF-foreign"
            credit.pdf_file.save(rendered_pdf_name(credit.pk, body), ContentFile(body))
            CreditApplication.objects.create(invoice=invoice, credit=credit, amount_chf=1)
            if member == self.member:
                deliver_credit_document(credit, body)
            else:
                deliver(participant=self.member, kind=DocumentKind.CREDIT_NOTE, document_number=number,
                        title="Copy", body=body)
        files = self.archive()
        self.assertEqual(json.loads(files["invoices.json"])[0]["recipient"], {})
        self.assertEqual(json.loads(files["email_logs.json"]), [])
        self.assertEqual({c["credit_number"] for c in json.loads(files["credits.json"])}, {"C1", "C2"})
        self.assertEqual(len(json.loads(files["credit_applications.json"])), 2)
        self.assertEqual(len(json.loads(files["documents.json"])), 3)
        self.assertEqual(list(files.values()).count(b"%PDF-credit"), 2)
        self.assertNotIn(b"foreign", b"".join(files.values()))
        omissions = json.loads(files["manifest.json"])["omissions"]
        self.assertEqual([row["reason"] for row in omissions], ["unverified_recipient"] * 4)

    def test_missing_and_link_bearing_pdfs_are_explicit_omissions(self):
        invoice = make_invoice(self.zev, self.member)
        invoice.pdf_file.save("qr.pdf", ContentFile(b"%PDF-sensitive"))
        InvoiceAccessToken.objects.create(invoice=invoice, prefix="prefix", secret="sensitive")
        deliver(participant=self.member, invoice=invoice, kind=DocumentKind.INVOICE,
                title="Copy", body=b"%PDF-sensitive")
        missing = make_invoice(self.zev, self.member)
        missing.recipient = {"party": str(self.member.party_id)}
        missing.pdf_file = "invoices/pdf/unavailable.pdf"
        missing.save(update_fields=["pdf_file", "recipient"])
        files = self.archive()
        self.assertNotIn(b"sensitive", b"".join(files.values()))
        reasons = {row["reason"] for row in json.loads(files["manifest.json"])["omissions"]}
        self.assertEqual(reasons, {"access_link", "possible_access_link", "unavailable"})
        self.assertEqual(ExportJob.objects.get().omitted_count, 3)
        self.assertEqual(ExportJob.objects.get().omitted_participant_ids, [])

    def test_size_limit_fails_without_a_partial_result(self):
        job = self.queue()
        with patch("exports.participant_archive.MAX_BYTES", 10), self.assertRaises(ExportNotPossibleError):
            execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertFalse(job.result_file)
        self.assertEqual(job.status, ExportJobStatus.FAILED)
        self.assertIn("size limit", job.error_message)
        self.assertEqual(job.error_code, "size_limit")

    def test_unsafe_storage_names_credentials_and_withdrawals_are_withheld(self):
        invoice = make_invoice(self.zev, self.member)
        invoice.recipient = {"party": str(self.member.party_id)}
        invoice.pdf_file = "invoices/pdf/../../unrelated.pdf"
        invoice.save(update_fields=["pdf_file", "recipient"])
        self.member.notes = "Pasted key ozv_example_credential"
        self.member.save(update_fields=["notes"])
        document, _ = deliver(
            participant=self.member, kind=DocumentKind.OPERATOR, title="Old", body=b"%PDF-withdrawn-content",
        )
        DeliveredDocument.objects.filter(pk=document.pk).update(withdrawn_at=timezone.now())
        deliver(
            participant=self.member, kind=DocumentKind.OPERATOR, title="Link", body=b"%PDF-opaque-upload",
        )
        files = self.archive()
        self.assertIsNone(json.loads(files["participant.json"])["notes"])
        self.assertFalse(any(path.endswith(".pdf") for path in files))
        self.assertNotIn(b"unrelated", b"".join(files.values()))
        reasons = {row["reason"] for row in json.loads(files["manifest.json"])["omissions"]}
        self.assertEqual(reasons, {"invalid", "withdrawn", "unverified_origin"})

    def test_a_pasted_token_of_any_kind_is_recognised(self):
        for namespace in (KEY_NAMESPACE, TOKEN_NAMESPACE, PUSH_TOKEN_NAMESPACE, PRICE_FEED_NAMESPACE):
            self.assertRegex(f"see {namespace}_prefix_example", _CREDENTIAL)
        for fragment in ("prefix#s=example", "#s=example", "#token=example"):
            self.assertRegex(fragment, _CREDENTIAL)

    def test_bank_payments_are_included_and_other_payers_are_not_named(self):
        self.member.party.title = "dr"
        self.member.party.save(update_fields=["title"])
        invoice = make_invoice(self.zev, self.member)
        other_invoice = make_invoice(self.zev, self.other)
        today = date(2026, 3, 1)

        def pay(key, payer, text, source=invoice):
            row = BankTransaction.objects.create(
                zev=self.zev, dedupe_key=key, amount="5.00", currency="CHF", booked_on=today, status="booked",
                debtor_name=payer, remittance=text,
            )
            Payment.objects.create(invoice=source, amount_chf="5.00", paid_on=today, bank_transaction=row)
            return str(row.pk)

        own = pay("a", f"{self.member.last_name.upper()} {self.member.first_name}", "Strom Januar")
        # Each of these contains the participant's name, but somebody else can have paid.
        others = [
            pay("b", f"{self.member.full_name} Immobilien AG", "private"),
            pay("c", f"{self.member.full_name} und Private Person", "private"),
            pay("d", "", "private"),
            pay("g", self.member.full_name, "private 210000000003139471430009017"),
            pay("h", self.member.full_name, "private"),
            pay("f", f"{self.member.full_name} {self.member.last_name}", "private"),
        ]
        self.zev.bank_payment_references.create(dedupe_key="h", reference="another-participant")
        pay("e", "Private Person", "private", source=other_invoice)
        BankTransaction.objects.filter(pk=others[0]).update(reference="another-participant")

        files = self.archive()

        payments = {row["id"]: row for row in json.loads(files["bank_payments.json"])}
        self.assertEqual(set(payments), {own, *others})
        self.assertEqual(payments[own]["remittance"], "Strom Januar")
        self.assertIsNone(payments[others[0]]["reference"])
        self.assertEqual({(payments[pk]["debtor_name"], payments[pk]["remittance"]) for pk in others}, {(None, None)})
        everything = b"".join(files.values()).lower()
        for word in (b"immobilien", b"private", b"210000000003139471430009017", b"another-participant"):
            self.assertNotIn(word, everything)
        redactions = json.loads(files["manifest.json"])["redactions"]
        self.assertEqual({row["reason"] for row in redactions}, {"possible_third_party"})

    def test_withheld_field_is_visible_even_without_file_omissions(self):
        self.member.notes = "Vertrag: https://cloud.example/x"
        self.member.save(update_fields=["notes"])
        files = self.archive()
        self.assertIsNone(json.loads(files["participant.json"])["notes"])
        self.assertNotIn(b"cloud.example", b"".join(files.values()))
        self.assertEqual(json.loads(files["manifest.json"])["redactions"], [{
            "section": "participant", "id": str(self.member.pk), "field": "notes",
            "reason": "possible_link_or_credential",
        }])
        data = self.client.get(JOBS).data[0]
        self.assertEqual(data["omitted_count"], 0)
        self.assertEqual(data["redacted_count"], 1)

    def test_withdrawn_delivery_cannot_link_to_a_separately_exported_contract(self):
        issue = ContractIssue.objects.create(
            participant=self.member, version=1, document_number="C1", language="de", pdf=b"%PDF-contract",
        )
        delivery, _ = deliver(participant=self.member, kind=DocumentKind.CONTRACT, title="Copy", contract_issue=issue)
        DeliveredDocument.objects.filter(pk=delivery.pk).update(withdrawn_at=timezone.now())
        files = self.archive()
        self.assertIsNone(json.loads(files["documents.json"])[0]["pdf"])
        self.assertEqual(files[f"contracts/{issue.pk}.pdf"], b"%PDF-contract")
        self.assertEqual(json.loads(files["manifest.json"])["omissions"], [
            {"file": f"documents/{delivery.pk}.pdf", "reason": "withdrawn"},
        ])

    def test_unverified_origins_are_withheld_without_searching_pdf_bytes(self):
        legacy = make_invoice(self.zev, self.member)
        legacy.pdf_file.save("legacy.pdf", ContentFile(b"%PDF-opaque"))
        imported = make_invoice(self.zev, self.member)
        imported.recipient = {"party": str(self.member.party_id)}
        imported.pdf_file.save("invoice_import.pdf", ContentFile(b"%PDF-opaque"))
        deliver_invoice_document(imported, b"%PDF-opaque")
        delivery, _ = deliver(
            participant=self.member, title="Report", kind=DocumentKind.ANNUAL_STATEMENT,
            period=(date(2026, 1, 1), date(2026, 12, 31)), body=b"%PDF-opaque",
        )
        # Imported deliveries have no local delivery event.
        AuditEvent.objects.filter(target_id=str(delivery.pk)).delete()
        files = self.archive()
        self.assertNotIn(b"opaque", b"".join(files.values()))
        self.assertEqual(len(json.loads(files["invoices.json"])), 2)
        reasons = [row["reason"] for row in json.loads(files["manifest.json"])["omissions"]]
        self.assertEqual(reasons, ["unverified_origin"] * 4)

    def test_oversized_file_and_contract_do_not_block_other_data(self):
        invoice = make_invoice(self.zev, self.member)
        invoice.recipient = {"party": str(self.member.party_id)}
        invoice.pdf_file.save("large.pdf", ContentFile(b"%PDF-large"))
        ContractIssue.objects.create(
            participant=self.member, version=1, document_number="C1", language="de", pdf=b"%PDF-large",
        )
        with patch("exports.participant_archive.MAX_PDF_BYTES", 8), patch("exports.participant_data.MAX_PDF_BYTES", 8):
            files = self.archive()
        self.assertNotIn(b"%PDF-large", b"".join(files.values()))
        reasons = [row["reason"] for row in json.loads(files["manifest.json"])["omissions"]]
        self.assertEqual(reasons, ["too_large", "too_large"])

    def test_get_requires_a_download_audit_record_but_head_does_not_record_a_handover(self):
        job = self.complete()
        url = f"{JOBS}{job.pk}/download/"
        self.assertEqual(self.client.head(url).status_code, 200)
        self.assertFalse(AuditEvent.objects.filter(action_type="participant_data_export.downloaded").exists())
        with patch("exports.views.record_audit_event", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.client.get(url)


@skipUnless(connection.vendor == "postgresql", "PostgreSQL isolation")
class ParticipantSnapshotTests(TransactionTestCase):
    def test_worker_uses_repeatable_read_outside_a_testcase_transaction(self):
        from .participant_data import _write

        manager = make_user("snapshot_manager")
        zev = make_zev(manager)
        member = make_participant(zev)
        job = ExportJob.objects.create(
            requester=manager, zev=zev, participant=member, export_type="participant_data",
            params={"participant_id": str(member.pk)},
        )

        def inspect_snapshot(out, claimed):
            with connection.cursor() as cursor:
                cursor.execute("SHOW transaction_isolation")
                self.assertEqual(cursor.fetchone()[0], "repeatable read")
            _write(out, claimed)

        with patch("exports.participant_data._write", side_effect=inspect_snapshot):
            execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual(job.status, ExportJobStatus.COMPLETED)
        self.addCleanup(job.result_file.delete, save=False)
        client = APIClient()
        authenticate(client, manager)
        response = client.get(f"{JOBS}{job.pk}/download/")
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertEqual(json.loads(archive.read("participant.json"))["id"], str(member.pk))
