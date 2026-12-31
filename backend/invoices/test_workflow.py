"""Invoice lifecycle workflow and regeneration guard tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
from threading import Event
from time import monotonic, sleep
from unittest import mock
from uuid import UUID

import pytest
from django.db import connection, connections, transaction
from django.test import TestCase
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from invoices import email_attempts
from invoices.engine import DynamicPriceGapError
from invoices.models import Invoice, InvoiceStatus
from invoices.test_helpers import make_invoice, make_participant, make_user, make_zev
from invoices.workflow import (
    InvoiceWorkflowError,
    approve_invoice,
    cancel_invoice,
    mark_invoice_paid,
    mark_invoice_sent,
    record_email_delivery,
)
from testing import factories
from testing.helpers import authenticate as auth
from testing.migrations import MigrationTestCase
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, Tariff, TariffCategory


class InvoiceWorkflowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("wf_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "WF ZEV")
        self.participant = make_participant(self.zev)
        auth(self.client, self.owner)

    def _action(self, invoice, action_url):
        return self.client.post(f"/api/v1/invoices/invoices/{invoice.pk}/{action_url}/")

    def test_approve_draft(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        resp = self._action(inv, "approve")
        self.assertEqual(resp.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.APPROVED)

    def test_approval_sets_the_invoice_date_and_starts_the_payment_term(self):
        self.zev.payment_term_days = 17
        self.zev.save(update_fields=["payment_term_days"])
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        Invoice.objects.filter(pk=inv.pk).update(invoice_date=date(2026, 1, 5), due_date=date(2026, 1, 22))

        # 21 February in Switzerland
        with mock.patch("invoices.workflow.timezone.now", return_value=datetime(2026, 2, 20, 23, 30, tzinfo=timezone.utc)):
            approve_invoice(inv)

        dates = (date(2026, 2, 21), date(2026, 3, 10))
        self.assertEqual((inv.invoice_date, inv.due_date), dates)
        inv.refresh_from_db()
        self.assertEqual((inv.invoice_date, inv.due_date), dates)

    def test_approve_already_approved_fails(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        resp = self._action(inv, "approve")
        self.assertEqual(resp.status_code, 400)

    def test_mark_sent_from_approved(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        resp = self._action(inv, "mark-sent")
        self.assertEqual(resp.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.SENT)
        self.assertIsNotNone(inv.sent_at)

    def test_mark_sent_from_draft_fails(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        resp = self._action(inv, "mark-sent")
        self.assertEqual(resp.status_code, 400)

    def test_mark_paid_from_sent(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        resp = self._action(inv, "mark-paid")
        self.assertEqual(resp.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.PAID)

    def test_mark_paid_from_draft_fails(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        resp = self._action(inv, "mark-paid")
        self.assertEqual(resp.status_code, 400)

    def test_cancel_draft(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        resp = self._action(inv, "cancel")
        self.assertEqual(resp.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.CANCELLED)

    def test_cancel_approved(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        resp = self._action(inv, "cancel")
        self.assertEqual(resp.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.CANCELLED)

    def test_cancel_sent(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        resp = self._action(inv, "cancel")
        self.assertEqual(resp.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, InvoiceStatus.CANCELLED)

    def test_cancel_paid_fails(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.PAID)
        resp = self._action(inv, "cancel")
        self.assertEqual(resp.status_code, 400)

    def test_cancel_already_cancelled_fails(self):
        inv = make_invoice(self.zev, self.participant, InvoiceStatus.CANCELLED)
        resp = self._action(inv, "cancel")
        self.assertEqual(resp.status_code, 400)


class InvoiceDateMigrationTests(MigrationTestCase):
    BEFORE = [("invoices", "0037_local_sale_direction")]
    AFTER = [("invoices", "0038_invoice_date")]

    def test_issued_invoices_keep_the_date_they_printed(self):
        zev = make_zev(make_user("date_owner", UserRole.USER), "Date ZEV")
        participant = make_participant(zev)
        OldInvoice = self.migrate(self.BEFORE).get_model("invoices", "Invoice")

        def create(number, created_at, approved_at=None, due_date=None):
            invoice = OldInvoice.objects.create(
                invoice_number=number, zev_id=zev.pk, participant_id=participant.pk,
                period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
                status="approved" if approved_at else "draft", approved_at=approved_at, due_date=due_date,
            )
            OldInvoice.objects.filter(pk=invoice.pk).update(created_at=created_at)
            return invoice.pk

        generated = datetime(2026, 2, 1, 23, 30, tzinfo=timezone.utc)  # 2 February in Switzerland
        approved = datetime(2026, 3, 20, 9, tzinfo=timezone.utc)
        imported = datetime(2026, 6, 1, 9, tzinfo=timezone.utc)
        draft = create("D-1", generated)
        issued = create("D-2", generated, approved, date(2026, 3, 4))
        transferred = create("D-3", imported, approved, date(2026, 3, 4))
        undated = create("D-4", imported, approved)

        Invoice_ = self.migrate(self.AFTER).get_model("invoices", "Invoice")

        self.assertEqual(
            dict(Invoice_.objects.values_list("pk", "invoice_date")),
            {
                draft: date(2026, 2, 2), issued: date(2026, 2, 2),
                transferred: date(2026, 2, 2), undated: date(2026, 6, 1),
            },
        )


class StaleInstanceConcurrencyTests(TestCase):
    """A stale invoice must not undo a committed transition (#572).

    Load the row twice and update one copy. The next action on the other copy
    must check the current database status.
    """

    def setUp(self):
        self.owner = make_user("stale_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Stale ZEV")
        self.participant = make_participant(self.zev)

    def test_a_paid_invoice_survives_a_stale_cancel(self):
        """Issue #572 repro A: mark_invoice_paid(A) commits `paid`; a
        cancel_invoice(B) whose in-memory copy still says `sent` must not
        undo that."""
        row = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        a = Invoice.objects.get(pk=row.pk)
        b = Invoice.objects.get(pk=row.pk)

        mark_invoice_paid(a)  # DB: sent -> paid

        with self.assertRaises(InvoiceWorkflowError):
            cancel_invoice(b)  # b's in-memory status is still "sent"

        row.refresh_from_db()
        self.assertEqual(row.status, InvoiceStatus.PAID)
        # The refused caller's own view is corrected to reality, not left stale.
        self.assertEqual(b.status, InvoiceStatus.PAID)

    def test_a_cancelled_invoice_survives_a_stale_email_delivery(self):
        """Issue #572 repro B: cancel_invoice(A) commits `cancelled`; an
        email job whose in-memory copy still says `approved` must not flip
        it back to `sent`."""
        row = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        a = Invoice.objects.get(pk=row.pk)
        b = Invoice.objects.get(pk=row.pk)

        cancel_invoice(a)  # DB: approved -> cancelled

        sent_at = django_timezone.now()
        previous_status = record_email_delivery(b, sent_at)  # b's in-memory status is still "approved"

        row.refresh_from_db()
        self.assertEqual(row.status, InvoiceStatus.CANCELLED)
        # Reports the real prior status, not the stale "approved" b was loaded with.
        self.assertEqual(previous_status, InvoiceStatus.CANCELLED)
        # The email genuinely was delivered — that's still worth recording.
        self.assertEqual(row.sent_at, sent_at)
        self.assertEqual(b.status, InvoiceStatus.CANCELLED)

    def test_stale_approve_after_a_concurrent_cancel_is_refused(self):
        row = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        a = Invoice.objects.get(pk=row.pk)
        b = Invoice.objects.get(pk=row.pk)

        cancel_invoice(a)  # DB: draft -> cancelled

        with self.assertRaises(InvoiceWorkflowError):
            approve_invoice(b)  # b's in-memory status is still "draft"

        row.refresh_from_db()
        self.assertEqual(row.status, InvoiceStatus.CANCELLED)

    def test_stale_mark_sent_after_a_concurrent_cancel_is_refused(self):
        row = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        a = Invoice.objects.get(pk=row.pk)
        b = Invoice.objects.get(pk=row.pk)

        cancel_invoice(a)  # DB: approved -> cancelled

        with self.assertRaises(InvoiceWorkflowError):
            mark_invoice_sent(b)  # b's in-memory status is still "approved"

        row.refresh_from_db()
        self.assertEqual(row.status, InvoiceStatus.CANCELLED)
        self.assertIsNone(row.sent_at)

    def test_a_second_stale_cancel_reports_already_cancelled_not_the_original_status(self):
        row = make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        a = Invoice.objects.get(pk=row.pk)
        b = Invoice.objects.get(pk=row.pk)

        cancel_invoice(a)  # DB: sent -> cancelled

        with self.assertRaises(InvoiceWorkflowError) as ctx:
            cancel_invoice(b)  # b's in-memory status is still "sent"
        self.assertEqual(ctx.exception.user_message, "Invoice is already cancelled.")

    def test_email_delivery_after_a_concurrent_mark_sent_does_not_error(self):
        """Two email attempts for the same invoice (e.g. a retried task)
        overlapping mark-sent: the second delivery must not raise, and must
        report the row's real prior status rather than the stale one it was
        loaded with."""
        row = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        a = Invoice.objects.get(pk=row.pk)
        b = Invoice.objects.get(pk=row.pk)

        mark_invoice_sent(a)  # DB: approved -> sent

        later_sent_at = django_timezone.now()
        previous_status = record_email_delivery(b, later_sent_at)  # b's in-memory status is still "approved"

        self.assertEqual(previous_status, InvoiceStatus.SENT)
        row.refresh_from_db()
        self.assertEqual(row.status, InvoiceStatus.SENT)
        self.assertEqual(row.sent_at, later_sent_at)


class InvoiceEngineGuardTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("guard_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "GuardZEV")
        self.participant = make_participant(self.zev)
        auth(self.client, self.owner)

    def _generate(self, participant_id):
        return self.client.post("/api/v1/invoices/invoices/generate/", {
            "participant_id": str(participant_id),
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
        })

    def test_regenerate_approved_invoice_returns_409(self):
        approved = make_invoice(self.zev, self.participant, InvoiceStatus.APPROVED)
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data, {
            "code": "invoice_not_replaceable",
            "reason": "issued",
            "invoice_number": approved.invoice_number,
            "error": f"Invoice {approved.invoice_number} already has status 'approved' and cannot be regenerated.",
        })

    def test_partially_covered_draft_returns_the_specific_409(self):
        draft = make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2026, 1, 1), date(2026, 2, 28)),
        )
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data, {
            "code": "invoice_not_replaceable",
            "reason": "partial_overlap",
            "invoice_number": draft.invoice_number,
            "error": f"Replacement period must cover the whole period of invoice {draft.invoice_number}.",
        })
        self.assertTrue(Invoice.objects.filter(pk=draft.pk).exists())

    def test_first_issued_overlap_in_lock_order_takes_precedence(self):
        for pk, status, start, end in (
            (1, InvoiceStatus.DRAFT, date(2025, 12, 31), date(2026, 1, 1)),
            (2, InvoiceStatus.APPROVED, date(2026, 1, 11), date(2026, 1, 20)),
            (3, InvoiceStatus.SENT, date(2026, 1, 2), date(2026, 1, 10)),
        ):
            Invoice.objects.create(
                id=UUID(int=pk), zev=self.zev, participant=self.participant,
                invoice_number=f"T-{pk}", status=status, period_start=start, period_end=end,
            )
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["reason"], "issued")
        self.assertEqual(resp.data["invoice_number"], "T-2")

    def test_regenerate_paid_invoice_returns_409(self):
        make_invoice(self.zev, self.participant, InvoiceStatus.PAID)
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 409)

    def test_regenerate_sent_invoice_returns_409(self):
        make_invoice(self.zev, self.participant, InvoiceStatus.SENT)
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 409)

    def test_regenerate_draft_invoice_succeeds(self):
        original = make_invoice(self.zev, self.participant, InvoiceStatus.DRAFT)
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 201)
        self.assertFalse(Invoice.objects.filter(pk=original.pk).exists())
        self.assertEqual(Invoice.objects.filter(participant=self.participant).count(), 1)

    def test_regenerate_cancelled_invoice_succeeds(self):
        original = make_invoice(self.zev, self.participant, InvoiceStatus.CANCELLED)
        resp = self._generate(self.participant.pk)
        self.assertEqual(resp.status_code, 201)
        self.assertFalse(Invoice.objects.filter(pk=original.pk).exists())
        self.assertEqual(Invoice.objects.filter(participant=self.participant).count(), 1)

    def test_dynamic_price_gap_returns_actionable_structured_error(self):
        source = DynamicTariffSource.objects.create(
            label="Grid dynamic",
            url="https://api.example.ch/grid",
            api_version="v1_0_5",
            tariff_type="grid",
            tariff_name="vario",
        )
        tariff = Tariff.objects.create(
            zev=self.zev,
            name="Grid dynamic",
            category=TariffCategory.GRID_FEES,
            billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID,
            valid_from="2026-01-01",
            dynamic_source=source,
        )
        missing_at = datetime(2026, 1, 5, 10, tzinfo=timezone.utc)

        with mock.patch(
            "invoices.views.generate_invoice",
            side_effect=DynamicPriceGapError(tariff=tariff, missing_at=missing_at),
        ):
            response = self._generate(self.participant.pk)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "dynamic_price_gap")
        self.assertEqual(response.data["source_id"], str(source.pk))
        self.assertEqual(response.data["missing_at"], missing_at.isoformat())


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("action", ["mark_paid", "claim_email"])
def test_concurrent_cancellation_serializes_on_the_row_lock(action):
    """Payment and email handoff must wait for a concurrent cancellation to commit."""
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL row locks and pg_blocking_pids")

    zev = factories.ZevFactory()
    participant = factories.ParticipantFactory(zev=zev)
    invoice = Invoice.objects.create(
        invoice_number="T-CONC-00001",
        zev=zev,
        participant=participant,
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        status=InvoiceStatus.SENT,
        total_chf=Decimal("42.00"),
    )

    if action == "claim_email":
        attempt = email_attempts.replace(invoice, participant.email)
    holder_ready, release, blocked_connected = Event(), Event(), Event()
    blocked_pid = []
    result = {}

    def hold_the_lock():
        # Stands in for an in-flight cancel_invoice: takes the row lock and
        # holds it open past the point where a competing writer would try
        # to acquire it too, then commits the cancellation.
        try:
            with transaction.atomic():
                Invoice.objects.select_for_update().get(pk=invoice.pk)
                holder_ready.set()
                assert release.wait(10), "Test did not release the row lock"
                Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.CANCELLED)
        finally:
            connections.close_all()

    def attempt_action():
        try:
            # Grabbed on this thread's own (as yet unused) connection before
            # the blocking call, so the pid is valid for the query that is
            # about to block — same trick as the evidence-locking test.
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                blocked_pid.append(cursor.fetchone()[0])
            blocked_connected.set()
            if action == "claim_email":
                result["claimed"] = email_attempts.claim(attempt.pk, invoice=invoice, subject="Invoice")
                return
            try:
                mark_invoice_paid(Invoice.objects.get(pk=invoice.pk))
                result["error"] = None
            except InvoiceWorkflowError as exc:
                result["error"] = exc.user_message
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        holder = pool.submit(hold_the_lock)
        assert holder_ready.wait(10)
        try:
            blocked = pool.submit(attempt_action)
            assert blocked_connected.wait(10)
            deadline = monotonic() + 5
            is_blocked = False
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT cardinality(pg_blocking_pids(%s))", [blocked_pid[0]])
                    is_blocked = cursor.fetchone()[0] > 0
                if is_blocked:
                    break
                sleep(0.01)
            assert is_blocked, f"{action} did not wait for the cancelling transaction's row lock"
        finally:
            release.set()
        holder.result(timeout=10)
        blocked.result(timeout=10)

    if action == "claim_email":
        assert result["claimed"] is False
        attempt.refresh_from_db()
        assert (attempt.status, attempt.send_started_at, attempt.error_code) == ("failed", None, "cancelled")
    else:
        assert result["error"] == "Only sent invoices can be marked as paid."
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.CANCELLED
