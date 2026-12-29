"""Period-wide invoice actions and retries of individual email deliveries."""

import logging
from datetime import date, timedelta
from io import BytesIO
from unittest import mock
from uuid import UUID
from zipfile import ZipFile

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent, AuditEventStatus
from config.logging import Event, SafeFormatter
from invoices import email_attempts
from invoices.models import EmailLog, Invoice, InvoiceGenerationRun, InvoiceStatus
from testing.factories import AdminFactory, InvoiceFactory, OwnerFactory, ParticipantFactory, ZevFactory
from testing.helpers import authenticate

pytestmark = pytest.mark.django_db

PERIOD_PAYLOAD = {
    "period_start": "2026-01-01",
    "period_end": "2026-01-31",
}


def _owner_client(owner):
    client = APIClient()
    authenticate(client, owner)
    return client


def _period_payload(zev):
    return {"zev_id": str(zev.id), **PERIOD_PAYLOAD}


def _invoice(participant, *, status=InvoiceStatus.DRAFT, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31), invoice_number=None):
    kwargs = {"invoice_number": invoice_number} if invoice_number else {}
    return InvoiceFactory(
        zev=participant.zev,
        participant=participant,
        status=status,
        period_start=period_start,
        period_end=period_end,
        **kwargs,
    )


class TestInvoiceBatchActions:
    def test_approve_all_approves_only_drafts_in_requested_period(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        draft = _invoice(participant, status=InvoiceStatus.DRAFT)
        approved = _invoice(participant, status=InvoiceStatus.APPROVED)
        other_period = _invoice(
            participant,
            status=InvoiceStatus.DRAFT,
            period_start=date(2026, 2, 1),
            period_end=date(2026, 2, 28),
        )
        client = _owner_client(owner)

        response = client.post("/api/v1/invoices/invoices/approve-all/", _period_payload(zev), format="json")

        assert response.status_code == 200
        assert response.data == {"approved": 1}
        draft.refresh_from_db()
        approved.refresh_from_db()
        other_period.refresh_from_db()
        assert draft.status == InvoiceStatus.APPROVED
        assert approved.status == InvoiceStatus.APPROVED
        assert other_period.status == InvoiceStatus.DRAFT

    def test_send_all_queues_only_approved_invoices_with_recipient(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        with_email = ParticipantFactory(zev=zev, email="with-email@example.com")
        without_email = ParticipantFactory(zev=zev, email="")
        draft_participant = ParticipantFactory(zev=zev, email="draft@example.com")
        sent_participant = ParticipantFactory(zev=zev, email="sent@example.com")
        approved_with_email = _invoice(with_email, status=InvoiceStatus.APPROVED)
        _invoice(without_email, status=InvoiceStatus.APPROVED)
        _invoice(draft_participant, status=InvoiceStatus.DRAFT)
        _invoice(sent_participant, status=InvoiceStatus.SENT)
        client = _owner_client(owner)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = client.post("/api/v1/invoices/invoices/send-all/", _period_payload(zev), format="json")

        assert response.status_code == 200
        assert response.data == {
            "queued": 1, "skipped": 1, "unconfirmed": 0, "invoice_ids": [str(approved_with_email.pk)],
        }
        attempt = EmailLog.objects.get()
        delay.assert_called_once_with(str(approved_with_email.pk), "with-email@example.com", str(attempt.pk))

    def test_send_all_leaves_out_invoices_whose_email_may_have_arrived(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        now = timezone.now()
        invoices, logs = {}, {}
        for name, log in {
            "unknown": {"status": EmailLog.Status.UNKNOWN},
            "sending": {"send_started_at": now},
            # The worker died before it could mark the invoice as sent.
            "sent": {"status": EmailLog.Status.SENT, "sent_at": now},
            "draft": {"status": EmailLog.Status.SENT, "sent_at": now - timedelta(days=2)},
            "waiting": {},
            "failed": {"status": EmailLog.Status.FAILED},
        }.items():
            invoices[name] = _invoice(
                ParticipantFactory(zev=zev, email=f"{name}@example.com"), status=InvoiceStatus.APPROVED,
            )
            logs[name] = EmailLog.objects.create(**{
                "invoice": invoices[name], "recipient": f"{name}@example.com", "subject": "Invoice",
                "pending_until": now + timedelta(minutes=5), **log,
            })
        Invoice.objects.update(approved_at=now - timedelta(days=1))

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(
                "/api/v1/invoices/invoices/send-all/", _period_payload(zev), format="json",
            )

        due = {str(invoices[name].pk) for name in ("draft", "waiting", "failed")}
        assert (response.data["queued"], response.data["skipped"], response.data["unconfirmed"]) == (3, 0, 3)
        assert set(response.data["invoice_ids"]) == {call.args[0] for call in delay.call_args_list} == due
        # The new job replaces the one still in the queue instead of adding to it.
        logs["waiting"].refresh_from_db()
        assert (logs["waiting"].status, logs["waiting"].error_code) == ("failed", "replaced")

    @pytest.mark.parametrize("outcome", ["sending", "sent", "unknown"])
    def test_send_all_skips_an_attempt_claimed_during_replacement(self, outcome):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        busy, other = [_invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.APPROVED) for _ in range(2)]
        attempt = email_attempts.replace(busy, busy.participant.email)
        unclaimed = email_attempts._unclaimed

        def claim_before_update(**lookup):
            if lookup.get("invoice") == busy:
                assert email_attempts.claim(attempt.pk, invoice=busy, subject="Invoice")
                if outcome == "sent":
                    EmailLog.objects.filter(pk=attempt.pk).update(status=EmailLog.Status.SENT, sent_at=timezone.now())
                elif outcome == "unknown":
                    email_attempts.lose_track(attempt.pk, "Lost connection")
            return unclaimed(**lookup)

        with (
            mock.patch.object(email_attempts, "_unclaimed", side_effect=claim_before_update),
            mock.patch("invoices.views.send_invoice_email_task.delay") as delay,
        ):
            response = _owner_client(owner).post(
                "/api/v1/invoices/invoices/send-all/", _period_payload(zev), format="json",
            )

        assert response.status_code == 200
        assert response.data == {"queued": 1, "skipped": 0, "unconfirmed": 1, "invoice_ids": [str(other.pk)]}
        delay.assert_called_once()
        assert EmailLog.objects.get(invoice=busy).send_started_at is not None
        event = AuditEvent.objects.get(action_type="invoice.send_all")
        assert event.status == AuditEventStatus.QUEUED
        assert event.metadata_json == {"queued": 1, "skipped": 0, "unconfirmed": 1}

    @pytest.mark.parametrize("meanwhile", ["delivery unknown", "sent"])
    def test_send_all_looks_again_before_it_queues_each_invoice(self, meanwhile):
        """An invoice at the end of a long batch can change while the others are queued."""
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        invoices = [_invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.APPROVED) for _ in range(2)]

        def change_the_other(invoice_id, *_args):
            other = next(invoice for invoice in invoices if str(invoice.pk) != invoice_id)
            if meanwhile == "sent":
                Invoice.objects.filter(pk=other.pk).update(status=InvoiceStatus.SENT)
            else:
                EmailLog.objects.create(
                    invoice=other, recipient="p@example.com", subject="Invoice", status=EmailLog.Status.UNKNOWN,
                )

        with mock.patch("invoices.views.send_invoice_email_task.delay", side_effect=change_the_other) as delay:
            response = _owner_client(owner).post(
                "/api/v1/invoices/invoices/send-all/", _period_payload(zev), format="json",
            )

        delay.assert_called_once()
        assert (response.data["queued"], response.data["unconfirmed"]) == (1, 1)

    def test_batch_actions_reject_other_owners_zev(self):
        owner = OwnerFactory()
        other_owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        client = _owner_client(other_owner)

        response = client.post("/api/v1/invoices/invoices/approve-all/", _period_payload(zev), format="json")

        assert response.status_code == 403

    def test_download_pdfs_returns_404_when_period_has_no_pdfs(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        _invoice(participant, status=InvoiceStatus.APPROVED)
        client = _owner_client(owner)

        response = client.post("/api/v1/invoices/invoices/download-pdfs/", _period_payload(zev), format="json")

        assert response.status_code == 404
        assert "No PDFs" in response.data["error"]

    def test_download_pdfs_returns_zip_for_available_pdfs(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant, status=InvoiceStatus.APPROVED)
        invoice.pdf_file.save("batch-invoice.pdf", ContentFile(b"PDF bytes"), save=True)
        client = _owner_client(owner)

        response = client.post("/api/v1/invoices/invoices/download-pdfs/", _period_payload(zev), format="json")

        assert response.status_code == 200
        assert response["Content-Type"] == "application/zip"
        assert "invoices-2026-01-01.zip" in response["Content-Disposition"]
        assert response.content

    @pytest.mark.parametrize("legacy_transfer", [False, True])
    def test_period_zip_matches_overview_after_replacement(self, legacy_transfer):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        client = _owner_client(owner)
        participant = ParticipantFactory(zev=zev)
        original = _invoice(participant, status=InvoiceStatus.CANCELLED)
        original.pdf_file.save("original.pdf", ContentFile(b"Original"))
        replacement = _invoice(participant)
        if legacy_transfer:
            # Old transfers inserted rows in invoice-number order, even after a prefix change.
            Invoice.objects.filter(pk=original.pk).update(created_at=replacement.created_at + timedelta(seconds=1))
        url = "/api/v1/invoices/invoices/"

        # A replacement without a PDF must not fall back to the old file.
        assert client.post(f"{url}download-pdfs/", _period_payload(zev), format="json").status_code == 404
        historical = client.get(f"{url}{original.pk}/pdf/")
        assert historical.status_code == 200
        assert b"".join(historical.streaming_content) == b"Original"
        assert client.get(f"{url}{original.pk}/").data["replaced_by"]["id"] == str(replacement.pk)

        replacement.pdf_file.save("replacement.pdf", ContentFile(b"Replacement"))
        lone_cancelled = _invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.CANCELLED)
        lone_cancelled.pdf_file.save("cancelled.pdf", ContentFile(b"Only invoice"))
        rows = client.get(f"{url}period-overview/", _period_payload(zev)).data["rows"]
        current = next(row["invoice"] for row in rows if row["participant_id"] == str(participant.pk))
        assert [prior["id"] for prior in current["replaces"]] == [str(original.pk)]
        expected = {row["invoice"]["invoice_number"] for row in rows if row["invoice"] and row["invoice"]["pdf_url"]}
        assert expected == {replacement.invoice_number, lone_cancelled.invoice_number}

        response = client.post(f"{url}download-pdfs/", _period_payload(zev), format="json")
        with ZipFile(BytesIO(response.content)) as archive:
            assert sorted(archive.namelist()) == sorted(f"{number}.pdf" for number in expected)
            assert archive.read(f"{replacement.invoice_number}.pdf") == b"Replacement"

    def test_download_pdfs_skips_and_logs_missing_file(self, caplog):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        available = _invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.APPROVED)
        missing = _invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.APPROVED)
        available.pdf_file.save("available.pdf", ContentFile(b"Available PDF"), save=True)
        missing.pdf_file.save("missing.pdf", ContentFile(b"Missing PDF"), save=True)
        storage_name = missing.pdf_file.name
        missing.pdf_file.storage.delete(storage_name)
        client = _owner_client(owner)

        with caplog.at_level(logging.WARNING, logger="invoices.views"):
            response = client.post(
                "/api/v1/invoices/invoices/download-pdfs/", _period_payload(zev), format="json",
            )

        assert response.status_code == 200
        filename = f"{available.invoice_number}.pdf"
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.namelist() == [filename]
            assert archive.read(filename) == b"Available PDF"

        [warning] = [
            record for record in caplog.records
            if record.name == "invoices.views" and record.levelno == logging.WARNING
        ]
        assert warning.msg is Event.PDF_SKIPPED
        assert warning.invoice_id == missing.pk
        line = SafeFormatter("json").format(warning)
        assert str(missing.pk) in line
        assert missing.invoice_number not in line
        assert storage_name not in line

    def test_download_pdfs_returns_empty_zip_when_all_files_are_missing(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        invoice = _invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.APPROVED)
        invoice.pdf_file = "invoices/pdf/all-missing.pdf"
        invoice.save(update_fields=["pdf_file"])
        client = _owner_client(owner)

        response = client.post("/api/v1/invoices/invoices/download-pdfs/", _period_payload(zev), format="json")

        assert response.status_code == 200
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.namelist() == []

    def test_download_pdfs_propagates_zip_write_failure(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        invoice = _invoice(ParticipantFactory(zev=zev), status=InvoiceStatus.APPROVED)
        invoice.pdf_file.save("zip-write-failure.pdf", ContentFile(b"PDF bytes"), save=True)
        client = _owner_client(owner)

        with (
            mock.patch.object(ZipFile, "writestr", side_effect=OSError("ZIP write failed")),
            pytest.raises(OSError, match="ZIP write failed"),
        ):
            client.post("/api/v1/invoices/invoices/download-pdfs/", _period_payload(zev), format="json")

    def test_generate_all_queues_background_task(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        ParticipantFactory(zev=zev)
        ParticipantFactory(zev=zev)
        # Left before the period: the task does not bill them, so they do not count.
        ParticipantFactory(zev=zev, valid_from=date(2025, 1, 1), valid_to=date(2025, 12, 31))
        client = _owner_client(owner)

        with mock.patch("invoices.views.generate_zev_invoices_task.delay") as delay:
            response = client.post("/api/v1/invoices/invoices/generate-all/", _period_payload(zev), format="json")

        assert response.status_code == 202
        assert response.data == {
            "detail": "Invoice generation queued.",
            "queued": True,
            "participant_count": 2,
        }
        run = InvoiceGenerationRun.objects.get()
        assert (run.zev_id, run.period_start, run.period_end) == (zev.pk, date(2026, 1, 1), date(2026, 1, 31))
        delay.assert_called_once_with(str(zev.id), "2026-01-01", "2026-01-31", str(run.pk))

    def test_generate_all_leaves_no_run_behind_when_nothing_was_queued(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        ParticipantFactory(zev=zev)
        with mock.patch("invoices.views.generate_zev_invoices_task.delay", side_effect=RuntimeError("no broker")):
            with pytest.raises(RuntimeError, match="no broker"):
                _owner_client(owner).post(
                    "/api/v1/invoices/invoices/generate-all/", _period_payload(zev), format="json",
                )
        assert not InvoiceGenerationRun.objects.exists()

    def test_generate_all_rejects_other_owners_zev(self):
        owner = OwnerFactory()
        other_owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        client = _owner_client(other_owner)

        with mock.patch("invoices.views.generate_zev_invoices_task.delay") as delay:
            response = client.post("/api/v1/invoices/invoices/generate-all/", _period_payload(zev), format="json")

        assert response.status_code == 403
        delay.assert_not_called()

    def test_generate_pdfs_all_queues_background_task(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        _invoice(participant, status=InvoiceStatus.APPROVED)
        client = _owner_client(owner)

        with mock.patch("invoices.views.generate_zev_pdfs_task.delay") as delay:
            response = client.post("/api/v1/invoices/invoices/generate-pdfs-all/", _period_payload(zev), format="json")

        assert response.status_code == 202
        assert response.data == {
            "detail": "PDF generation queued.",
            "queued": True,
            "invoice_count": 1,
        }
        delay.assert_called_once_with(str(zev.id), "2026-01-01", "2026-01-31")


class TestBulkGenerationTasks:
    def test_generate_zev_invoices_task_calls_engine_for_period(self):
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)

        with mock.patch("invoices.engine.generate_invoices_for_zev", return_value=([], [])) as engine:
            generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        engine.assert_called_once_with(zev, date(2026, 1, 1), date(2026, 1, 31), on_progress=mock.ANY)

    def test_generate_zev_pdfs_task_renders_period_invoices(self):
        from invoices.tasks import generate_zev_pdfs_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant, status=InvoiceStatus.APPROVED)
        _invoice(
            participant,
            status=InvoiceStatus.DRAFT,
            period_start=date(2026, 2, 1),
            period_end=date(2026, 2, 28),
        )

        with mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf:
            generate_zev_pdfs_task(str(zev.id), "2026-01-01", "2026-01-31")

        save_pdf.assert_called_once()
        assert save_pdf.call_args[0][0].pk == invoice.pk

    def test_generate_all_records_aborted_audit_event_when_pdf_batch_dies(self):
        """A timeout or worker crash during PDF rendering must not skip the
        audit event: invoices are already saved, so the aborted outcome has
        to reach the audit trail. No successful-document count is invented."""
        from audit.models import AuditEvent, AuditEventStatus
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        # The engine numbers from this ZEV's counter, so a distinct prefix
        # keeps the factory's global INV- sequence from colliding with it.
        zev = ZevFactory(owner=owner, invoice_prefix="ABT")
        for _ in range(4):
            _invoice(ParticipantFactory(zev=zev))

        with (
            mock.patch("invoices.pdf.save_invoice_pdf"),
            mock.patch(
                "invoices.tasks._render_pdfs",
                side_effect=TimeoutError("PDF batch deadline exceeded"),
            ) as render_pdfs,
        ):
            with pytest.raises(TimeoutError):
                generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        render_pdfs.assert_called_once()
        event = AuditEvent.objects.filter(action_type="invoice.generate_all").latest("created_at")
        assert event.status == AuditEventStatus.FAILED
        assert event.metadata_json["aborted"] is True
        assert event.metadata_json["invoice_count"] == 4
        assert event.metadata_json["phase"] == "rendering"
        assert "aborted" in event.summary

    def test_generate_all_propagates_original_error_when_abort_audit_fails(self):
        """A failed audit write must not replace the original task failure:
        the aborted-batch event is best-effort, so the soft time limit still
        reaches Celery."""
        from billiard.exceptions import SoftTimeLimitExceeded
        from django.db import DatabaseError

        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner, invoice_prefix="ABT")
        for _ in range(4):
            _invoice(ParticipantFactory(zev=zev))

        with (
            mock.patch("invoices.pdf.save_invoice_pdf"),
            mock.patch(
                "invoices.tasks._render_pdfs",
                side_effect=SoftTimeLimitExceeded(),
            ),
            mock.patch(
                "invoices.tasks.record_audit_event",
                side_effect=DatabaseError("audit store unavailable"),
            ),
        ):
            with pytest.raises(SoftTimeLimitExceeded):
                generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

    def test_generate_all_records_aborted_audit_event_when_creation_dies(self):
        """A soft time limit during invoice creation must also reach the audit
        trail, recording the creation phase. Creation never returned, so no
        invoice/failure counts are invented."""
        from billiard.exceptions import SoftTimeLimitExceeded

        from audit.models import AuditEvent, AuditEventStatus
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner, invoice_prefix="ABT")

        with mock.patch(
            "invoices.engine.generate_invoices_for_zev",
            side_effect=SoftTimeLimitExceeded(),
        ):
            with pytest.raises(SoftTimeLimitExceeded):
                generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        event = AuditEvent.objects.filter(action_type="invoice.generate_all").latest("created_at")
        assert event.status == AuditEventStatus.FAILED
        assert event.metadata_json["aborted"] is True
        assert event.metadata_json["phase"] == "creation"
        assert "invoice_count" not in event.metadata_json
        assert "failures" not in event.metadata_json
        assert "aborted" in event.summary

    def test_generate_pdfs_all_records_aborted_audit_event_when_batch_dies(self):
        from audit.models import AuditEvent, AuditEventStatus
        from invoices.tasks import generate_zev_pdfs_task

        owner = OwnerFactory()
        # The engine numbers from this ZEV's counter, so a distinct prefix
        # keeps the factory's global INV- sequence from colliding with it.
        zev = ZevFactory(owner=owner, invoice_prefix="ABT")
        for _ in range(4):
            _invoice(ParticipantFactory(zev=zev))

        with (
            mock.patch("invoices.pdf.save_invoice_pdf"),
            mock.patch(
                "invoices.tasks._render_pdfs",
                side_effect=RuntimeError("PDF worker exited with status 1"),
            ) as render_pdfs,
        ):
            with pytest.raises(RuntimeError):
                generate_zev_pdfs_task(str(zev.id), "2026-01-01", "2026-01-31")

        render_pdfs.assert_called_once()
        event = AuditEvent.objects.filter(
            action_type="invoice.generate_pdfs_all",
        ).latest("created_at")
        assert event.status == AuditEventStatus.FAILED
        assert event.metadata_json["aborted"] is True
        # An aborted batch has no meaningful generated/failed counts.
        assert "generated" not in event.metadata_json
        assert "failed" not in event.metadata_json
        assert "aborted" in event.summary

    def test_serial_pdf_loop_propagates_soft_time_limit(self):
        """A soft time limit is an abort, not a per-invoice failure: it must
        propagate so the aborted-batch audit fires instead of counting it."""
        from billiard.exceptions import SoftTimeLimitExceeded

        from invoices.tasks import _render_pdfs

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        invoice = _invoice(ParticipantFactory(zev=zev))
        with (
            mock.patch("invoices.pdf.build_invoice_pdf_period_context", side_effect=SoftTimeLimitExceeded),
            pytest.raises(SoftTimeLimitExceeded),
        ):
            _render_pdfs([invoice])
        with (
            mock.patch("invoices.pdf.build_invoice_pdf_period_context"),
            mock.patch("invoices.pdf.save_invoice_pdf", side_effect=SoftTimeLimitExceeded),
            pytest.raises(SoftTimeLimitExceeded),
        ):
            _render_pdfs([invoice])

    def test_render_pdfs_prefetches_items_once_per_batch(self):
        """Both production entry shapes — the engine's plain list and a plain
        period queryset — must render with a single items query, not one per
        invoice. Like a real render, the fake save touches the items."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from invoices.models import Invoice
        from invoices.tasks import _render_pdfs
        from testing.factories import InvoiceItemFactory

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        for _ in range(3):
            InvoiceItemFactory(invoice=_invoice(ParticipantFactory(zev=zev)))

        def _entries(shape):
            qs = Invoice.objects.filter(zev=zev).order_by("invoice_number")
            return list(qs) if shape == "list" else qs

        for shape in ("list", "queryset"):
            with (
                mock.patch(
                    "invoices.pdf.build_invoice_pdf_period_context",
                    return_value=mock.sentinel.ctx,
                ),
                mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf,
            ):
                save_pdf.side_effect = (
                    lambda inv, period_context=None: list(inv.items.all())
                )
                with CaptureQueriesContext(connection) as ctx:
                    assert _render_pdfs(_entries(shape)) == 0
            item_queries = [
                q for q in ctx.captured_queries if "invoices_invoiceitem" in q["sql"]
            ]
            assert len(item_queries) == 1, f"{shape} entry issued per-invoice item queries"

    def test_pdf_batch_builds_one_context_per_zev_period(self):
        from invoices.pdf import _build_template_context
        from invoices.tasks import _render_pdfs

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        invoices = [
            _invoice(ParticipantFactory(zev=zev)),
            _invoice(ParticipantFactory(zev=zev)),
        ]
        shares_by_date = {}
        period_stats = ({}, [])
        zev_totals_by_ts = ({}, {})
        assignment_windows = mock.sentinel.assignment_windows

        with (
            mock.patch(
                "invoices.pdf.eligible_participant_shares",
                return_value=shares_by_date,
            ) as build_shares,
            mock.patch(
                "invoices.pdf.community_totals_by_timestamp",
                return_value=zev_totals_by_ts,
            ) as build_totals,
            mock.patch(
                "invoices.pdf.AssignmentWindows.for_zev",
                return_value=assignment_windows,
            ) as build_windows,
            mock.patch(
                "invoices.pdf._compute_period_participant_stats",
                return_value=period_stats,
            ) as build_stats,
            mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf,
        ):
            failed = _render_pdfs(invoices)

        assert failed == 0
        build_shares.assert_called_once_with(
            zev, date(2026, 1, 1), date(2026, 1, 31),
        )
        build_totals.assert_called_once()
        build_windows.assert_called_once_with(
            zev, date(2026, 1, 1), date(2026, 1, 31),
        )
        build_stats.assert_called_once_with(
            invoices[0],
            shares_by_date=shares_by_date,
            zev_totals_by_ts=zev_totals_by_ts,
            assignment_windows=assignment_windows,
        )
        assert save_pdf.call_count == 2
        contexts = [call.kwargs["period_context"] for call in save_pdf.call_args_list]
        assert contexts[0] is contexts[1]
        assert contexts[0].shares_by_date is shares_by_date
        assert contexts[0].participant_stats is period_stats
        assert contexts[0].zev_totals_by_ts is zev_totals_by_ts
        assert contexts[0].assignment_windows is assignment_windows

        other_period = _invoice(
            ParticipantFactory(zev=zev),
            period_start=date(2026, 2, 1),
            period_end=date(2026, 2, 28),
        )
        with pytest.raises(ValueError, match="does not match invoice scope"):
            _build_template_context(other_period, period_context=contexts[0])

    def test_pdf_batch_does_not_retry_a_failed_period_context(self):
        from invoices.tasks import _render_pdfs

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        invoices = [
            _invoice(ParticipantFactory(zev=zev)),
            _invoice(ParticipantFactory(zev=zev)),
        ]
        other_period = _invoice(
            ParticipantFactory(zev=zev),
            period_start=date(2026, 2, 1),
            period_end=date(2026, 2, 28),
        )

        with (
            mock.patch(
                "invoices.pdf.build_invoice_pdf_period_context",
                side_effect=[
                    ValueError("invalid shared data"),
                    mock.sentinel.other_period_context,
                ],
            ) as build_context,
            mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf,
        ):
            failed = _render_pdfs([*invoices, other_period])

        assert failed == 2
        assert build_context.call_args_list == [
            mock.call(invoices[0]),
            mock.call(other_period),
        ]
        save_pdf.assert_called_once_with(
            other_period,
            period_context=mock.sentinel.other_period_context,
        )


class TestPdfsAreProducedWithTheInvoice:
    """A PDF is part of producing an invoice, not a later step the operator has
    to remember: without one the invoice cannot be reviewed, downloaded or
    emailed, and the missing-PDF state was a rung on the batch action ladder."""

    def test_bulk_generation_renders_a_pdf_for_every_invoice(self):
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoices = [
            _invoice(participant),
            _invoice(participant, period_start=date(2026, 2, 1), period_end=date(2026, 2, 28)),
        ]

        with mock.patch("invoices.engine.generate_invoices_for_zev", return_value=(invoices, [])):
            with mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf:
                generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        assert save_pdf.call_count == 2
        assert {call[0][0].pk for call in save_pdf.call_args_list} == {i.pk for i in invoices}

    def test_one_failing_pdf_does_not_cost_the_others_theirs(self):
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoices = [
            _invoice(participant),
            _invoice(participant, period_start=date(2026, 2, 1), period_end=date(2026, 2, 28)),
            _invoice(participant, period_start=date(2026, 3, 1), period_end=date(2026, 3, 31)),
        ]

        with mock.patch("invoices.engine.generate_invoices_for_zev", return_value=(invoices, [])):
            with mock.patch(
                "invoices.pdf.save_invoice_pdf",
                side_effect=[ValueError("bad debtor address"), None, None],
            ) as save_pdf:
                generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        assert save_pdf.call_count == 3

    def test_single_generate_accepts_a_period_outside_membership(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev, valid_from=date(2026, 2, 1))
        with mock.patch("invoices.views.generate_invoice_pdf_task.delay"):
            response = _owner_client(owner).post(
                "/api/v1/invoices/invoices/generate/",
                {"participant_id": str(participant.pk), **PERIOD_PAYLOAD}, format="json",
            )
        assert response.status_code == 201
        assert response.data["participant"] == participant.pk
        assert response.data["status"] == InvoiceStatus.DRAFT

    def test_single_generate_queues_the_pdf_instead_of_blocking_the_response(self):
        """Rendering takes seconds; the caller only needs the invoice back."""
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        client = _owner_client(owner)

        with mock.patch("invoices.views.generate_invoice_pdf_task.delay") as queued:
            with mock.patch("invoices.views.generate_invoice", return_value=_invoice(participant)) as engine:
                response = client.post(
                    "/api/v1/invoices/invoices/generate/",
                    {"participant_id": str(participant.id), **PERIOD_PAYLOAD},
                    format="json",
                )

        assert response.status_code == 201
        engine.assert_called_once()
        queued.assert_called_once()

    def test_a_broker_outage_does_not_lose_the_generated_invoice(self):
        """The invoice is the deliverable and it is already committed. Failing
        the request because the queue is down would report an error for work
        that succeeded, leaving the operator unaware the invoice exists — while
        the PDF itself is recoverable (the email task renders one lazily, and
        there is a per-invoice regenerate action)."""
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        client = _owner_client(owner)

        with mock.patch(
            "invoices.views.generate_invoice_pdf_task.delay",
            side_effect=ConnectionError("Error 111 connecting to localhost:6379"),
        ):
            with mock.patch("invoices.views.generate_invoice", return_value=_invoice(participant)):
                response = client.post(
                    "/api/v1/invoices/invoices/generate/",
                    {"participant_id": str(participant.id), **PERIOD_PAYLOAD},
                    format="json",
                )

        assert response.status_code == 201

    def test_generate_invoice_pdf_task_renders_the_named_invoice(self):
        from invoices.tasks import generate_invoice_pdf_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant)

        with mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf:
            generate_invoice_pdf_task(str(invoice.pk))

        save_pdf.assert_called_once()
        assert save_pdf.call_args[0][0].pk == invoice.pk

    def test_generate_invoice_pdf_task_tolerates_a_deleted_invoice(self):
        from invoices.tasks import generate_invoice_pdf_task

        import uuid

        with mock.patch("invoices.pdf.save_invoice_pdf") as save_pdf:
            generate_invoice_pdf_task(str(uuid.uuid4()))

        save_pdf.assert_not_called()


class TestBulkGenerationIsolatesPerParticipantFailures:
    """One participant's failure must not cost the rest of the ZEV its
    billing run — the invoice batch mirrors the PDF batch isolation
    (``_render_pdfs``)."""

    def test_one_locked_invoice_does_not_abort_the_batch(self):
        from invoices.engine import generate_invoices_for_zev

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        blocked = ParticipantFactory(zev=zev)
        ok = ParticipantFactory(zev=zev)
        _invoice(blocked, status=InvoiceStatus.APPROVED, invoice_number="INV-90001")

        result = generate_invoices_for_zev(zev, date(2026, 1, 1), date(2026, 1, 31))

        assert [invoice.participant_id for invoice in result.invoices] == [ok.id]
        assert len(result.failures) == 1
        assert result.failures[0]["participant_id"] == str(blocked.id)
        assert result.failures[0]["participant_name"] == blocked.full_name
        assert "cannot be regenerated" in result.failures[0]["error"].lower()

    def test_task_reports_partial_success_in_the_audit_event(self):
        from audit.models import AuditEvent, AuditEventStatus
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        blocked = ParticipantFactory(zev=zev)
        ParticipantFactory(zev=zev)
        _invoice(blocked, status=InvoiceStatus.APPROVED, invoice_number="INV-90001")

        with mock.patch("invoices.pdf.save_invoice_pdf"):
            generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        event = AuditEvent.objects.filter(action_type="invoice.generate_all").latest("created_at")
        assert event.status == AuditEventStatus.FAILED
        assert event.metadata_json["invoice_count"] == 1
        assert len(event.metadata_json["failures"]) == 1
        assert event.metadata_json["failures"][0]["participant_id"] == str(blocked.id)
        assert "1 participant(s) failed" in event.summary

    def test_shared_context_failure_reports_every_participant_in_the_audit_event(self):
        """A failure in the once-per-batch shared setup must look exactly like N
        individual failures to the caller and to the audit trail (ADR 0011): no
        invoice is created, every participant gets a failure entry, and the task
        still writes a FAILED audit event instead of crashing before it."""
        from audit.models import AuditEvent, AuditEventStatus
        from invoices.models import Invoice
        from invoices.tasks import generate_zev_invoices_task

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        first = ParticipantFactory(zev=zev)
        second = ParticipantFactory(zev=zev)

        with mock.patch(
            "invoices.engine.InvoiceGenerationContext.build",
            side_effect=RuntimeError("boom: shared build"),
        ) as build:
            generate_zev_invoices_task(str(zev.id), "2026-01-01", "2026-01-31")

        build.assert_called_once()
        assert Invoice.objects.filter(zev=zev).count() == 0

        event = AuditEvent.objects.filter(action_type="invoice.generate_all").latest("created_at")
        assert event.status == AuditEventStatus.FAILED
        assert event.metadata_json["invoice_count"] == 0
        assert {f["participant_id"] for f in event.metadata_json["failures"]} == {str(first.id), str(second.id)}
        assert all(f["error"] == "boom: shared build" for f in event.metadata_json["failures"])
        assert "2 participant(s) failed" in event.summary

    def test_empty_batch_does_not_build_shared_context(self):
        """No participants -> no shared build, empty result (unchanged from main)."""
        from invoices.engine import generate_invoices_for_zev

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)

        with mock.patch("invoices.engine.InvoiceGenerationContext.build") as build:
            result = generate_invoices_for_zev(zev, date(2026, 1, 1), date(2026, 1, 31))

        build.assert_not_called()
        assert result.invoices == []
        assert result.failures == []

    def test_failed_participant_gives_its_invoice_number_back(self):
        """A post-allocation failure returns the number despite stale instance state."""
        from django.db import IntegrityError
        from invoices.engine import generate_invoices_for_zev
        from invoices.models import Invoice

        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        # Participant ordering is (last_name, first_name), so the failing
        # participant sorts first and is processed before the two successes.
        failing = ParticipantFactory(zev=zev, last_name="AAA")
        ParticipantFactory(zev=zev, last_name="BBB")
        ParticipantFactory(zev=zev, last_name="CCC")

        real_create = Invoice.objects.create

        def failing_create(**kwargs):
            if kwargs["participant"].id == failing.id:
                raise IntegrityError("simulated constraint violation")
            return real_create(**kwargs)

        with mock.patch.object(Invoice.objects, "create", side_effect=failing_create):
            result = generate_invoices_for_zev(zev, date(2026, 1, 1), date(2026, 1, 31))

        # The failed participant consumed (and gave back) number 1; the two
        # successes then take 01 and 02 — gapless and collision-free, not the
        # [02, 03] with a phantom second failure the stale counter would cause.
        ok_ids = {p.id for p in zev.participants.exclude(id=failing.id)}
        assert {i.participant_id for i in result.invoices} == ok_ids
        assert {i.invoice_number for i in result.invoices} == {"INV-00001", "INV-00002"}
        assert len(result.failures) == 1
        assert result.failures[0]["participant_id"] == str(failing.id)
        assert "simulated constraint violation" in result.failures[0]["error"]


NOT_EMAILABLE = "Only approved or sent invoices can be emailed."


def _assert_denied(invoice, action_type):
    event = AuditEvent.objects.get(action_type=action_type)
    assert event.status == AuditEventStatus.DENIED
    assert event.target_id == str(invoice.pk)


class TestInvoiceSendEmailAction:
    @pytest.mark.parametrize("invoice_status", [InvoiceStatus.DRAFT, InvoiceStatus.PAID, InvoiceStatus.CANCELLED])
    def test_send_email_refuses_other_statuses(self, invoice_status):
        owner = OwnerFactory()
        participant = ParticipantFactory(zev=ZevFactory(owner=owner))
        invoice = _invoice(participant, status=invoice_status)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(f"/api/v1/invoices/invoices/{invoice.pk}/send-email/")

        assert response.status_code == 400
        assert response.data["error"] == NOT_EMAILABLE
        delay.assert_not_called()
        _assert_denied(invoice, "invoice.send_email")

    def test_send_email_refuses_a_draft_for_an_admin_too(self):
        participant = ParticipantFactory(zev=ZevFactory(owner=OwnerFactory()))
        invoice = _invoice(participant, status=InvoiceStatus.DRAFT)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(AdminFactory()).post(f"/api/v1/invoices/invoices/{invoice.pk}/send-email/")

        assert response.status_code == 400
        assert response.data["error"] == NOT_EMAILABLE
        delay.assert_not_called()
        _assert_denied(invoice, "invoice.send_email")

    @pytest.mark.parametrize("invoice_status", [InvoiceStatus.APPROVED, InvoiceStatus.SENT])
    def test_send_email_queues_approved_and_sent(self, invoice_status):
        owner = OwnerFactory()
        participant = ParticipantFactory(zev=ZevFactory(owner=owner))
        invoice = _invoice(participant, status=invoice_status)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(f"/api/v1/invoices/invoices/{invoice.pk}/send-email/")

        assert response.status_code == 200
        attempt = EmailLog.objects.get()
        assert (attempt.status, attempt.recipient) == (EmailLog.Status.PENDING, participant.email)
        delay.assert_called_once_with(str(invoice.pk), participant.email, str(attempt.pk))

    def test_send_email_waits_while_an_attempt_is_at_the_mail_server(self):
        owner = OwnerFactory()
        invoice = _invoice(ParticipantFactory(zev=ZevFactory(owner=owner)), status=InvoiceStatus.APPROVED)
        attempt = EmailLog.objects.create(
            invoice=invoice, recipient="p@example.com", subject="Invoice",
            send_started_at=timezone.now(), pending_until=timezone.now() + timedelta(minutes=5),
        )
        client = _owner_client(owner)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            responses = [
                client.post(f"/api/v1/invoices/invoices/{invoice.pk}/send-email/"),
                client.post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{attempt.pk}/"),
            ]

        for response in responses:
            assert response.status_code == 409
            assert response.json()["code"] == "email_in_progress"
        delay.assert_not_called()
        assert EmailLog.objects.get() == attempt

    def test_a_person_may_send_again_when_delivery_is_unknown(self):
        owner = OwnerFactory()
        participant = ParticipantFactory(zev=ZevFactory(owner=owner))
        invoice = _invoice(participant, status=InvoiceStatus.APPROVED)
        lost = EmailLog.objects.create(
            invoice=invoice, recipient=participant.email, subject="Invoice", status=EmailLog.Status.UNKNOWN,
        )

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(f"/api/v1/invoices/invoices/{invoice.pk}/send-email/")

        assert response.status_code == 200
        delay.assert_called_once()
        lost.refresh_from_db()
        assert lost.status == EmailLog.Status.UNKNOWN

    def test_a_broker_outage_marks_the_attempt_failed(self):
        owner = OwnerFactory()
        invoice = _invoice(ParticipantFactory(zev=ZevFactory(owner=owner)), status=InvoiceStatus.APPROVED)
        with mock.patch("invoices.views.send_invoice_email_task.delay", side_effect=RuntimeError("no broker")):
            with pytest.raises(RuntimeError, match="no broker"):
                _owner_client(owner).post(f"/api/v1/invoices/invoices/{invoice.pk}/send-email/")
        assert EmailLog.objects.get().status == EmailLog.Status.FAILED


class TestInvoiceRetryEmailAction:
    @pytest.mark.parametrize("new_status", [None, EmailLog.Status.SENT, EmailLog.Status.PENDING, EmailLog.Status.FAILED])
    def test_rejects_pending_or_superseded_attempt(self, new_status):
        owner = OwnerFactory()
        participant = ParticipantFactory(zev=ZevFactory(owner=owner))
        invoice = _invoice(participant, status=InvoiceStatus.SENT)
        first = EmailLog.objects.create(
            id=UUID(int=1), invoice=invoice, recipient="old@example.com", subject="Invoice",
            status=EmailLog.Status.FAILED if new_status else EmailLog.Status.PENDING,
        )
        if new_status:
            latest = EmailLog.objects.create(
                id=UUID(int=2), invoice=invoice, recipient="new@example.com", subject="Invoice", status=new_status,
            )
            EmailLog.objects.filter(pk=latest.pk).update(created_at=first.created_at)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{first.pk}/")

        assert response.status_code == (409 if new_status else 400)
        delay.assert_not_called()
        _assert_denied(invoice, "invoice.retry_email")

    @pytest.mark.parametrize("invoice_status", [InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED])
    def test_retry_email_refuses_draft_and_cancelled(self, invoice_status):
        owner = OwnerFactory()
        participant = ParticipantFactory(zev=ZevFactory(owner=owner))
        invoice = _invoice(participant, status=invoice_status)
        email_log = EmailLog.objects.create(
            invoice=invoice, recipient="failed@example.com", subject="Invoice", status=EmailLog.Status.FAILED,
        )

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(
                f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{email_log.pk}/"
            )

        assert response.status_code == 400
        assert response.data["error"] == "Draft and cancelled invoices cannot be emailed."
        delay.assert_not_called()
        _assert_denied(invoice, "invoice.retry_email")

    def test_retry_email_rejects_already_sent_log(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant, status=InvoiceStatus.SENT)
        email_log = EmailLog.objects.create(
            invoice=invoice,
            recipient="sent@example.com",
            subject="Invoice",
            status=EmailLog.Status.SENT,
        )
        client = _owner_client(owner)

        response = client.post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{email_log.pk}/")

        assert response.status_code == 400
        assert response.data["error"] == "Email already sent."

    @pytest.mark.parametrize("invoice_status", [InvoiceStatus.APPROVED, InvoiceStatus.SENT, InvoiceStatus.PAID])
    def test_retry_email_queues_failed_log_recipient(self, invoice_status):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant, status=invoice_status)
        email_log = EmailLog.objects.create(
            invoice=invoice,
            recipient="failed@example.com",
            subject="Invoice",
            status=EmailLog.Status.FAILED,
            error_message="smtp down",
        )
        client = _owner_client(owner)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = client.post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{email_log.pk}/")

        assert response.status_code == 200
        assert response.data["detail"] == "Email retry queued for failed@example.com."
        attempt = EmailLog.objects.exclude(pk=email_log.pk).get()
        delay.assert_called_once_with(str(invoice.pk), "failed@example.com", str(attempt.pk))

    @pytest.mark.parametrize("newer", [EmailLog.Status.UNKNOWN, EmailLog.Status.SENT, EmailLog.Status.FAILED])
    def test_retry_email_refuses_an_attempt_that_is_no_longer_the_newest(self, newer):
        owner = OwnerFactory()
        invoice = _invoice(ParticipantFactory(zev=ZevFactory(owner=owner)), status=InvoiceStatus.APPROVED)
        old, _newer = (
            EmailLog.objects.create(invoice=invoice, recipient="p@example.com", subject="Invoice", status=status)
            for status in (EmailLog.Status.FAILED, newer)
        )

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = _owner_client(owner).post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{old.pk}/")

        assert response.status_code == 409
        assert response.json()["code"] == "email_attempt_outdated"
        delay.assert_not_called()
        assert EmailLog.objects.count() == 2

    def test_retry_email_refuses_a_log_whose_recipient_was_swept(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant, status=InvoiceStatus.APPROVED)
        email_log = EmailLog.objects.create(
            invoice=invoice, recipient="", subject="Invoice", status=EmailLog.Status.FAILED,
        )
        client = _owner_client(owner)

        with mock.patch("invoices.views.send_invoice_email_task.delay") as delay:
            response = client.post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{email_log.pk}/")

        assert response.status_code == 400
        assert "privacy retention sweep" in response.data["error"]
        delay.assert_not_called()

    def test_retry_email_rejects_log_from_different_invoice(self):
        owner = OwnerFactory()
        zev = ZevFactory(owner=owner)
        participant = ParticipantFactory(zev=zev)
        invoice = _invoice(participant, status=InvoiceStatus.APPROVED)
        other_invoice = _invoice(participant, status=InvoiceStatus.APPROVED)
        other_log = EmailLog.objects.create(
            invoice=other_invoice,
            recipient="other@example.com",
            subject="Invoice",
            status=EmailLog.Status.FAILED,
        )
        client = _owner_client(owner)

        response = client.post(f"/api/v1/invoices/invoices/{invoice.pk}/retry-email/{other_log.pk}/")

        assert response.status_code == 404
