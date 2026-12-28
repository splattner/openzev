"""PostgreSQL lock interleavings for irreversible participant removal."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from queue import Queue
from threading import Event
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection, connections, transaction
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts.jwt_utils import make_jwt_for_user
from accounts.models import UserRole
from audit.models import AuditEvent
from exports.models import ExportJob, ExportType
from exports.tasks import execute_export_job
from inbox.test_helpers import make_contract_issue
from invoices import engine
from invoices.models import InvoiceStatus, Payment
from invoices.test_helpers import make_invoice
from invoices.workflow import correct_invoice, delete_payment
from metering.models import SupplementarySource
from metering.supplementary.testing import SOURCES_URL, enable_feature
from testing.helpers import create_managed_zev, make_user

from .models import MeteringPoint, MeteringPointAssignment, Participant, Zev
from .test_manager_concurrency import contend, waits_for_lock


START, END = date(2025, 1, 1), date(2025, 1, 31)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
class RetentionLockTests(TransactionTestCase):
    def setUp(self):
        self.admin = make_user("retention_lock_admin", UserRole.ADMIN)
        self.access = AccessToken(make_jwt_for_user(self.admin)["access"])
        self.zev = create_managed_zev(name="Locks", owner=make_user("locks_owner"), start_date=START)
        self.member = Participant.objects.create(zev=self.zev, last_name="Held", valid_from=START, valid_to=END)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)

    def request(self, verb, url, **data):
        client = APIClient()
        # Supply the live login for credential writes without running
        # authentication queries inside the transaction being observed.
        client.force_authenticate(self.admin, token=self.access)
        return getattr(client, verb)(url, data, format="json")

    def anonymize(self):
        return self.request("post", f"/api/v1/zev/participants/{self.member.pk}/anonymize/",
                            confirm_name=self.member.full_name)

    @staticmethod
    def worker(operation, *args, **kwargs):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")
            return operation(*args, **kwargs)
        finally:
            connections.close_all()

    def during_archive(self, *args, move=None, **kwargs):
        """Let another request read the old row, then commit as it asks for a lock."""
        locking = Event()

        def signal_lock(execute, sql, params, many, context):
            if "FOR UPDATE" in sql or "FOR NO KEY UPDATE" in sql:
                locking.set()
            return execute(sql, params, many, context)

        def competing_request():
            with connection.execute_wrapper(signal_lock):
                return self.request(*args, **kwargs)

        with transaction.atomic():
            if move is not None:
                MeteringPointAssignment.objects.filter(pk=move.pk).update(participant=self.member)
            response = self.anonymize()
            self.assertEqual(response.status_code, 200, response.content)
            pending = self.pool.submit(self.worker, competing_request)
            self.assertTrue(locking.wait(5))
        return pending.result(timeout=10)

    def test_archive_waits_for_generation_and_refuses_the_new_draft(self):
        draft, response = contend(lambda: engine.generate_invoice(self.member, START, END), self.anonymize)
        self.assertEqual(draft.status, InvoiceStatus.DRAFT)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.data["code"], "open_invoices")
        self.member.refresh_from_db()
        self.assertIsNone(self.member.anonymized_at)

    def test_generator_rechecks_after_archive_commits(self):
        archived, response = contend(self.anonymize, lambda: self.request(
            "post", "/api/v1/invoices/invoices/generate/",
            participant_id=self.member.pk, period_start=START, period_end=END,
        ))
        self.assertEqual(archived.status_code, 200, archived.content)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "already_anonymized")
        self.assertFalse(self.member.invoices.exists())

    def test_personal_export_waiting_on_membership_cannot_queue_after_archive(self):
        response = self.during_archive(
            "post", "/api/v1/exports/jobs/", export_type=ExportType.PARTICIPANT_DATA,
            zev_id=str(self.zev.pk), params={"participant_id": str(self.member.pk)},
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.data["code"], "participant_unavailable")
        self.assertFalse(ExportJob.objects.exists())

    def test_personal_download_waiting_on_membership_cannot_start_after_archive(self):
        job = ExportJob.objects.create(
            requester=self.admin, zev=self.zev, participant=self.member, export_type=ExportType.PARTICIPANT_DATA,
            params={"participant_id": str(self.member.pk)},
        )
        execute_export_job(str(job.pk))
        job.refresh_from_db()
        self.addCleanup(job.result_file.delete, save=False)
        response = self.during_archive("get", f"/api/v1/exports/jobs/{job.pk}/download/")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(AuditEvent.objects.filter(action_type="participant_data_export.downloaded").exists())
        self.assertFalse(job.result_file.storage.exists(job.result_file.name))

    def test_archive_waits_for_credit_numbering_and_sees_the_new_balance(self):
        invoice = make_invoice(self.zev, self.member, InvoiceStatus.PAID, (START, END))
        Payment.objects.create(invoice=invoice, amount_chf=invoice.total_chf, paid_on=END)
        allocate = Zev.next_credit_note_number
        archive_pid = Queue()
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_backend_pid()")
            holder = cursor.fetchone()[0]

        def archive():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                archive_pid.put(cursor.fetchone()[0])
            return self.anonymize()

        def number_during_archive(zev):
            nonlocal pending
            # The correction holds the invoice. Removal must wait before it
            # locks the ZEV row that allocate() is about to request.
            pending = self.pool.submit(self.worker, archive)
            self.assertTrue(waits_for_lock(archive_pid.get(timeout=5), holder, pending))
            return allocate(zev)

        pending = None
        with patch.object(Zev, "next_credit_note_number", number_during_archive):
            correct_invoice(invoice, kind="adjustment", reason="Overcharged", amount_chf=Decimal("30"))
        response = pending.result(timeout=10)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.data["code"], "open_credits")
        self.member.refresh_from_db()
        self.assertIsNone(self.member.anonymized_at)

    def test_payment_correction_reopening_an_invoice_blocks_departure(self):
        invoice = make_invoice(self.zev, self.member, InvoiceStatus.PAID, (START, END))
        payment = Payment.objects.create(invoice=invoice, amount_chf=invoice.total_chf, paid_on=END)
        locking = Event()

        def signal_invoice_lock(execute, sql, params, many, context):
            if 'FROM "invoices_invoice"' in sql and "FOR UPDATE" in sql:
                locking.set()
            return execute(sql, params, many, context)

        def archive():
            with connection.execute_wrapper(signal_invoice_lock):
                return self.anonymize()

        with transaction.atomic():
            delete_payment(payment)
            pending = self.pool.submit(self.worker, archive)
            self.assertTrue(locking.wait(5))
        response = pending.result(timeout=10)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.data["code"], "open_invoices")
        self.member.refresh_from_db()
        self.assertIsNone(self.member.anonymized_at)

    def test_moving_assignment_cannot_remove_archived_history(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Other")
        meter = MeteringPoint.objects.create(zev=self.zev, meter_id="MOVE", meter_type="bidirectional")
        assignment = MeteringPointAssignment.objects.create(
            metering_point=meter, participant=self.member, valid_from=START, valid_to=END,
        )
        make_invoice(self.zev, self.member, InvoiceStatus.PAID, (START, END))
        response = self.during_archive("patch", f"/api/v1/zev/metering-point-assignments/{assignment.pk}/",
                                       participant=other.pk)
        self.assertEqual(response.status_code, 400)
        assignment.refresh_from_db()
        self.assertEqual(assignment.participant_id, self.member.pk)

    def test_meter_deletion_waits_for_the_holder_before_locking_assignments(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Other")
        meter = MeteringPoint.objects.create(zev=self.zev, meter_id="DELETE", meter_type="bidirectional")
        assignment = MeteringPointAssignment.objects.create(
            metering_point=meter, participant=self.member, valid_from=START, valid_to=END,
        )
        url = f"/api/v1/zev/metering-point-assignments/{assignment.pk}/"
        pid = Queue()

        def delete_meter():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                pid.put(cursor.fetchone()[0])
            return self.request("delete", f"/api/v1/zev/metering-points/{meter.pk}/")

        for verb, data, status in (("patch", {"participant": other.pk}, 200), ("delete", {}, 204)):
            with self.subTest(verb=verb), transaction.atomic():
                # Pause the assignment write between the two locks.
                Participant.objects.select_for_update().values("pk").get(pk=assignment.participant_id)
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    holder = cursor.fetchone()[0]
                pending = self.pool.submit(self.worker, delete_meter)
                self.assertTrue(waits_for_lock(pid.get(timeout=5), holder, pending))
                response = self.request(verb, url, **data)
                self.assertEqual(response.status_code, status, response.content)
            refused = pending.result(timeout=10)
            self.assertEqual(refused.status_code, 400, refused.content)
            self.assertIn("Meter assignments changed", str(refused.data))
            if verb == "patch":
                assignment.refresh_from_db()
        self.assertEqual(self.request("delete", f"/api/v1/zev/metering-points/{meter.pk}/").status_code, 204)

    def test_rotation_waiting_on_source_cannot_reconnect_it(self):
        enable_feature()
        meter = MeteringPoint.objects.create(zev=self.zev, meter_id="SOURCE", meter_type="bidirectional")
        source = SupplementarySource.objects.create(metering_point=meter, participant=self.member, provider="push")
        # The issuer lock precedes the source lock. Wait for actual contention
        # with the archiving transaction before allowing it to commit.
        archived, response = contend(self.anonymize, lambda: self.request(
            "post", f"{SOURCES_URL}{source.pk}/rotate-push-token/",
        ))
        self.assertEqual(archived.status_code, 200, archived.content)
        self.assertEqual(response.status_code, 400)
        source.refresh_from_db()
        self.assertFalse(source.enabled or source.push_token_hash)

    def test_stale_delete_cannot_remove_a_moved_assignment(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Other")
        meter = MeteringPoint.objects.create(zev=self.zev, meter_id="STALE", meter_type="bidirectional")
        assignment = MeteringPointAssignment.objects.create(
            metering_point=meter, participant=other, valid_from=START, valid_to=END,
        )
        make_invoice(self.zev, self.member, InvoiceStatus.PAID, (START, END))
        response = self.during_archive("delete", f"/api/v1/zev/metering-point-assignments/{assignment.pk}/",
                                       move=assignment)
        self.assertEqual(response.status_code, 400)
        assignment.refresh_from_db()
        self.assertEqual(assignment.participant_id, self.member.pk)

    def test_charge_waiting_for_the_community_lock_rechecks_bearers(self):
        response = self.during_archive("post", "/api/v1/invoices/charges/", zev=self.zev.pk,
                                       description="Repair", amount_chf="30.00", charge_date=END)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.zev.charges.exists())

    def test_contract_delivery_cannot_use_a_stale_recipient(self):
        issue = make_contract_issue(self.member, self.admin)
        response = self.during_archive("post", "/api/v1/inbox/documents/deliver-contract/", contract_issue=issue.pk)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.member.delivered_documents.exists())
