"""Invoice jobs whose worker was killed (``invoices.job_recovery``, ADR 0059).

A kill leaves no exception to assert on, so most tests write the row the dead
worker would have left and move its deadline into the past. What matters is the
other side as well: slow work is left alone, a late worker still publishes its
PDF, and an email that may have arrived is never sent again by itself.
"""

from datetime import date, timedelta
from decimal import Decimal
from smtplib import SMTPDataError, SMTPRecipientsRefused, SMTPSenderRefused, SMTPServerDisconnected
from unittest import mock

import pytest
from celery.exceptions import Retry
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from audit.models import AuditEvent, AuditEventSource, AuditEventStatus
from inbox.models import DeliveredDocument
from invoices import email_attempts, job_recovery
from invoices.models import (
    Credit, CreditKind, EmailLog, Invoice, InvoiceGenerationRun, InvoicePdfStatus, InvoiceStatus,
)
from invoices.pdf import InvoicePdfSupersededError
from invoices.tasks import (
    _render_pdfs, generate_credit_pdf_task, generate_zev_invoices_task, send_invoice_email_task,
    sweep_interrupted_invoice_jobs,
)
from invoices.workflow import cancel_invoice, correct_invoice, mark_invoice_paid
from notifications.models import Notification
from testing.factories import InvoiceFactory, OwnerFactory, ParticipantFactory, ZevFactory
from zev.models import Participant, Zev

pytestmark = pytest.mark.django_db

PENDING, READY, FAILED = InvoicePdfStatus.PENDING, InvoicePdfStatus.READY, InvoicePdfStatus.FAILED
JANUARY = ("2026-01-01", "2026-01-31")
# The server answers that it will not take the message.
REFUSED = SMTPDataError(451, b"try again later")
OPEN_CONNECTION = "django.core.mail.backends.locmem.EmailBackend.open"


def _ago(**delta):
    return timezone.now() - timedelta(**delta)


def _ahead(**delta):
    return timezone.now() + timedelta(**delta)


def _invoice(zev=None, *, email="recipient@example.com", pdf=False, **fields):
    participant = ParticipantFactory(zev=zev or ZevFactory(owner=OwnerFactory()), email=email)
    invoice = InvoiceFactory(
        zev=participant.zev, participant=participant, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
        **{"status": InvoiceStatus.APPROVED, **fields},
    )
    if pdf:
        invoice.pdf_file.save("invoice_test.pdf", ContentFile(b"PDF"), save=True)
    return invoice


def _credit(**fields):
    invoice = _invoice(status=InvoiceStatus.SENT, approved_at=timezone.now(), total_chf=Decimal("42.00"))
    mark_invoice_paid(invoice)
    credit = correct_invoice(invoice, kind=CreditKind.REVERSAL, reason="Test")["credit"]
    Credit.objects.filter(pk=credit.pk).update(**fields)
    return credit


def _attempt(invoice, **fields):
    return EmailLog.objects.create(invoice=invoice, **{
        "recipient": "recipient@example.com", "subject": "Invoice", "pending_until": _ago(minutes=1), **fields,
    })


def _event(action_type):
    event = AuditEvent.objects.get(action_type=action_type)
    assert (event.status, event.source) == (AuditEventStatus.FAILED, AuditEventSource.CELERY)
    assert event.metadata_json["stale"] is True
    return event


def _send(invoice, attempt):
    send_invoice_email_task.run(str(invoice.pk), attempt.recipient, str(attempt.pk))


def _sweep_after_deadline(attempt):
    EmailLog.objects.filter(pk=attempt.pk).update(pending_until=_ago(minutes=1))
    return job_recovery.sweep()["emails"]


def _emails(**counts):
    return {"unsent": 0, "uncertain": 0, "delivered": 0, **counts}


class TestPdfs:
    def test_a_lost_render_becomes_failed_and_is_audited(self):
        invoice = _invoice(pdf_status=PENDING, pdf_pending_until=_ago(minutes=1))

        assert sweep_interrupted_invoice_jobs()["invoice_pdfs"] == 1

        invoice.refresh_from_db()
        assert invoice.pdf_status == FAILED
        assert _event("invoice.generate_pdf").target_id == str(invoice.pk)
        assert sweep_interrupted_invoice_jobs()["invoice_pdfs"] == 0
        assert AuditEvent.objects.filter(action_type="invoice.generate_pdf").count() == 1

    def test_a_lost_credit_note_becomes_failed_and_can_still_be_rendered(self):
        credit = _credit(pdf_status=PENDING, pdf_pending_until=_ago(minutes=1))

        assert job_recovery.sweep()["credit_pdfs"] == 1

        credit.refresh_from_db()
        assert credit.pdf_status == FAILED
        assert _event("credit.generate_pdf").target_id == str(credit.pk)
        generate_credit_pdf_task.run(str(credit.pk))
        credit.refresh_from_db()
        assert credit.pdf_status == READY and credit.pdf_file

    def test_work_before_its_deadline_and_finished_work_are_left_alone(self):
        waiting = _invoice(pdf_status=PENDING, **{"pdf_pending_until": _ahead(minutes=1)})
        # A finished render keeps its old deadline.
        done = _invoice(pdf=True, pdf_status=READY, pdf_pending_until=_ago(days=1))

        assert job_recovery.sweep()["invoice_pdfs"] == 0

        waiting.refresh_from_db()
        done.refresh_from_db()
        assert (waiting.pdf_status, done.pdf_status) == (PENDING, READY)

    def test_a_queued_job_outlasts_the_longest_backup_and_a_redelivery(self):
        assert job_recovery.QUEUED_FOR > timedelta(seconds=int(settings.BACKUP_RUNNER_TIMEOUT_S))
        assert job_recovery.QUEUED_FOR > timedelta(hours=2)

    def test_a_long_batch_keeps_the_invoices_at_its_end_alive(self):
        """The last invoice waits for all the others: only progress may count."""
        zev = ZevFactory(owner=OwnerFactory())
        first, second, last = (_invoice(zev, pdf_status=PENDING, pdf_pending_until=_ahead(hours=4)) for _ in range(3))
        clock = [0.0]
        left = []

        def render(invoice, **_kwargs):
            deadline = Invoice.objects.values_list("pdf_pending_until", flat=True).get(pk=last.pk)
            left.append(deadline - timezone.now())
            # Twenty minutes per PDF: the batch runs for twice RUNNING_FOR.
            clock[0] += 20 * 60
            Invoice.objects.filter(pk=last.pk).update(pdf_pending_until=deadline - timedelta(minutes=20))

        with (
            mock.patch("invoices.job_recovery.monotonic", side_effect=lambda: clock[0]),
            mock.patch("invoices.pdf.save_invoice_pdf", side_effect=render),
        ):
            assert _render_pdfs([first, second, last]) == 0

        assert len(left) == 3 and all(remaining > timedelta(minutes=29) for remaining in left)

    def test_a_sign_of_life_between_query_and_update_wins(self):
        invoice = _invoice(pdf_status=PENDING, pdf_pending_until=_ago(minutes=1))

        def renewed_after_the_query(queryset):
            rows = list(queryset)
            Invoice.objects.filter(pk=invoice.pk).update(pdf_pending_until=_ahead(minutes=30))
            return rows

        with mock.patch("invoices.job_recovery.list", side_effect=renewed_after_the_query, create=True):
            assert job_recovery._fail_lost_pdfs(
                Invoice, timezone.now(), action_type="invoice.generate_pdf", number_field="invoice_number", noun="invoice",
            ) == 0

        invoice.refresh_from_db()
        assert invoice.pdf_status == PENDING
        assert not AuditEvent.objects.filter(action_type="invoice.generate_pdf").exists()

    def test_a_worker_that_finishes_after_the_sweep_still_publishes(self):
        invoice = _invoice(pdf_status=PENDING, pdf_pending_until=_ahead(hours=4))

        def swept_while_rendering(*_args, **_kwargs):
            Invoice.objects.filter(pk=invoice.pk).update(pdf_pending_until=_ago(minutes=1))
            assert job_recovery.sweep()["invoice_pdfs"] == 1
            return b"%PDF-1.7\n"

        with mock.patch("invoices.pdf.generate_pdf", side_effect=swept_while_rendering):
            assert _render_pdfs([Invoice.objects.get(pk=invoice.pk)]) == 0

        invoice.refresh_from_db()
        assert invoice.pdf_status == READY
        with invoice.pdf_file.open("rb") as handle:
            assert handle.read() == b"%PDF-1.7\n"

    def test_a_render_queued_before_the_upgrade_gets_the_full_wait_first(self):
        invoice = _invoice(pdf_status=PENDING)

        assert job_recovery.sweep()["invoice_pdfs"] == 0
        invoice.refresh_from_db()
        assert invoice.pdf_status == PENDING
        assert invoice.pdf_pending_until > _ahead(hours=3)

        Invoice.objects.filter(pk=invoice.pk).update(pdf_pending_until=_ago(minutes=1))
        assert job_recovery.sweep()["invoice_pdfs"] == 1


class TestSweepingEmails:
    def test_an_attempt_that_never_reached_the_mail_server_failed(self, mailoutbox):
        invoice = _invoice()
        attempt = _attempt(invoice)

        assert job_recovery.sweep()["emails"] == _emails(unsent=1)

        attempt.refresh_from_db()
        assert (attempt.status, attempt.error_code) == (EmailLog.Status.FAILED, EmailLog.ErrorCode.INTERRUPTED)
        assert _event("invoice.email_task").metadata_json["delivery"] == "not_sent"
        assert not mailoutbox

    def test_an_attempt_cut_off_during_smtp_is_unknown_and_not_resent(self, mailoutbox):
        invoice = _invoice()
        attempt = _attempt(invoice, send_started_at=_ago(minutes=31))

        with mock.patch("invoices.tasks.send_invoice_email_task.apply_async") as queue:
            assert job_recovery.sweep()["emails"] == _emails(uncertain=1)

        attempt.refresh_from_db()
        invoice.refresh_from_db()
        assert attempt.status == EmailLog.Status.UNKNOWN
        assert (invoice.status, invoice.sent_at) == (InvoiceStatus.APPROVED, None)
        assert "unknown" in _event("invoice.email_sent").summary
        queue.assert_not_called()
        assert not mailoutbox

    def test_attempts_before_their_deadline_are_left_alone(self):
        invoice = _invoice()
        _attempt(invoice, pending_until=_ahead(minutes=1))
        _attempt(invoice, pending_until=_ahead(minutes=1), send_started_at=_ago(minutes=29))

        assert job_recovery.sweep()["emails"] == _emails()

    def test_a_pending_row_from_before_the_upgrade_is_unknown(self):
        """Those rows were written right before SMTP, so the email may be out."""
        invoice = _invoice()
        old, recent = (_attempt(invoice, pending_until=None) for _ in range(2))
        EmailLog.objects.filter(pk=old.pk).update(created_at=_ago(hours=1))

        assert job_recovery.sweep()["emails"] == _emails(uncertain=1)

        old.refresh_from_db()
        recent.refresh_from_db()
        assert (old.status, recent.status) == (EmailLog.Status.UNKNOWN, EmailLog.Status.PENDING)

    def test_an_email_that_went_out_marks_its_invoice_as_sent(self, mailoutbox):
        """The worker died after the log was written and before the invoice was."""
        lost, recent, draft = (_invoice(pdf=True) for _ in range(3))
        sent_at = _ago(minutes=31)
        for invoice, at in ((lost, sent_at), (recent, _ago(minutes=5)), (draft, sent_at)):
            _attempt(invoice, status=EmailLog.Status.SENT, sent_at=at)
        # This email carried the draft: the approved invoice still has to go out.
        Invoice.objects.filter(pk=draft.pk).update(approved_at=_ago(minutes=20))

        assert job_recovery.sweep()["emails"] == _emails(delivered=1)
        assert job_recovery.sweep()["emails"] == _emails()

        lost.refresh_from_db()
        assert (lost.status, lost.sent_at) == (InvoiceStatus.SENT, sent_at)
        for invoice in (recent, draft):
            invoice.refresh_from_db()
            assert invoice.status == InvoiceStatus.APPROVED
        event = AuditEvent.objects.get(action_type="invoice.email_sent")
        assert (event.status, event.target_id) == (AuditEventStatus.SUCCESS, str(lost.pk))
        assert not mailoutbox

    def test_the_audit_event_never_names_the_recipient(self):
        """The participant may have been archived while the job was lost."""
        invoice = _invoice(email="private@example.com")
        _attempt(invoice, recipient="private@example.com", send_started_at=_ago(minutes=31))
        Participant.objects.filter(pk=invoice.participant_id).update(anonymized_at=timezone.now(), user=None)

        job_recovery.sweep()

        event = _event("invoice.email_sent")
        assert "private@example.com" not in f"{event.summary} {event.metadata_json}"


class TestSendingEmails:
    @pytest.mark.parametrize("when", ["queued", "connecting"])
    @pytest.mark.parametrize("legacy", [False, True])
    def test_cancellation_before_claim_stops_a_ready_pdf(self, mailoutbox, when, legacy):
        invoice = _invoice(pdf=True)
        attempt = None if legacy else email_attempts.replace(invoice, invoice.participant.email)
        if when == "queued":
            cancel_invoice(invoice)

        def connect():
            assert when == "connecting"
            cancel_invoice(invoice)

        with mock.patch(OPEN_CONNECTION, side_effect=connect), mock.patch.object(send_invoice_email_task, "retry") as retry:
            if legacy:
                send_invoice_email_task.run(str(invoice.pk), invoice.participant.email)
            else:
                _send(invoice, attempt)

        retry.assert_not_called()
        assert not mailoutbox
        assert not DeliveredDocument.objects.filter(invoice=invoice).exists()
        invoice.refresh_from_db()
        assert (invoice.status, invoice.sent_at) == (InvoiceStatus.CANCELLED, None)
        if not legacy or when == "connecting":
            log = invoice.email_logs.get()
            assert (log.status, log.send_started_at) == (EmailLog.Status.FAILED, None)
            assert log.error_code == EmailLog.ErrorCode.CANCELLED

    @pytest.mark.django_db(transaction=True)
    def test_cancellation_during_smtp_does_not_hide_delivery_or_reopen_the_invoice(self):
        from django.db import connection

        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, invoice.participant.email)

        def accept():
            assert not connection.in_atomic_block
            cancel_invoice(invoice)
            return 1

        with mock.patch("invoices.tasks.EmailMessage.send", side_effect=accept):
            _send(invoice, attempt)
        invoice.refresh_from_db()
        attempt.refresh_from_db()
        assert (invoice.status, attempt.status) == (InvoiceStatus.CANCELLED, EmailLog.Status.SENT)
        assert invoice.sent_at == attempt.sent_at is not None
        assert DeliveredDocument.objects.filter(invoice=invoice).exists()

    @pytest.mark.parametrize("status", [InvoiceStatus.SENT, InvoiceStatus.PAID])
    def test_a_resend_or_paid_invoice_retry_can_still_be_claimed(self, mailoutbox, status):
        invoice = _invoice(status=status, pdf=True, sent_at=_ago(hours=1))
        failed = _attempt(invoice, status=EmailLog.Status.FAILED)
        _send(invoice, email_attempts.replace_failed(failed))
        invoice.refresh_from_db()
        assert invoice.status == status
        assert len(mailoutbox) == 1

    def test_zero_messages_is_a_refusal_and_only_the_retry_can_deliver(self, mailoutbox):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, invoice.participant.email)
        with (
            mock.patch("invoices.tasks.EmailMessage.send", return_value=0),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=Retry()),
            pytest.raises(Retry),
        ):
            _send(invoice, attempt)

        invoice.refresh_from_db()
        attempt.refresh_from_db()
        assert (invoice.status, invoice.sent_at) == (InvoiceStatus.APPROVED, None)
        assert (attempt.status, attempt.sent_at) == (EmailLog.Status.FAILED, None)
        assert attempt.error_code == EmailLog.ErrorCode.NOT_SENT
        assert not DeliveredDocument.objects.filter(invoice=invoice).exists()
        assert AuditEvent.objects.get(action_type="invoice.email_sent").status == AuditEventStatus.FAILED
        waiting = invoice.email_logs.get(status=EmailLog.Status.PENDING)
        _send(invoice, attempt)
        _send(invoice, waiting)
        assert len(mailoutbox) == 1
        invoice.refresh_from_db()
        assert invoice.status == InvoiceStatus.SENT

    def test_zero_messages_after_cancellation_cannot_schedule_a_retry(self):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, invoice.participant.email)

        def refuse():
            cancel_invoice(invoice)
            return 0

        with (
            mock.patch("invoices.tasks.EmailMessage.send", side_effect=refuse),
            mock.patch.object(send_invoice_email_task, "retry") as retry,
            pytest.raises(email_attempts.InvoiceEmailNotSent),
        ):
            _send(invoice, attempt)
        retry.assert_not_called()
        assert invoice.email_logs.get().status == EmailLog.Status.FAILED
        assert not DeliveredDocument.objects.filter(invoice=invoice).exists()
        invoice.refresh_from_db()
        assert (invoice.status, invoice.sent_at) == (InvoiceStatus.CANCELLED, None)

    @pytest.mark.parametrize("result", [None, True, False, 2])
    def test_an_unexpected_send_result_is_not_retried(self, result):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, invoice.participant.email)
        with (
            mock.patch("invoices.tasks.EmailMessage.send", return_value=result),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=AssertionError("must not retry")),
        ):
            _send(invoice, attempt)
        log = invoice.email_logs.get()
        assert (log.status, log.error_code) == (EmailLog.Status.UNKNOWN, EmailLog.ErrorCode.UNEXPECTED_RESULT)
        invoice.refresh_from_db()
        assert (invoice.status, invoice.sent_at) == (InvoiceStatus.APPROVED, None)

    def test_an_attempt_is_sent_once_even_if_the_job_is_delivered_twice(self, mailoutbox):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        _send(invoice, attempt)
        _send(invoice, attempt)

        assert len(mailoutbox) == 1
        assert EmailLog.objects.get().status == EmailLog.Status.SENT

    @pytest.mark.parametrize("closed_by", ["sweep", "newer send"])
    def test_a_job_whose_attempt_was_closed_sends_nothing(self, mailoutbox, closed_by):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")
        if closed_by == "sweep":
            _sweep_after_deadline(attempt)
        else:
            email_attempts.replace(invoice, "recipient@example.com")

        _send(invoice, attempt)

        assert not mailoutbox
        attempt.refresh_from_db()
        assert attempt.status == EmailLog.Status.FAILED

    def test_an_attempt_closed_while_its_pdf_renders_is_not_sent(self, mailoutbox):
        invoice = _invoice()
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        def replaced_meanwhile(target, **_kwargs):
            target.pdf_file.save("late.pdf", ContentFile(b"PDF"), save=False)
            email_attempts.replace(invoice, "recipient@example.com")

        with mock.patch("invoices.pdf.save_invoice_pdf", side_effect=replaced_meanwhile):
            _send(invoice, attempt)

        assert not mailoutbox

    def test_success_after_the_sweep_corrects_the_unknown_delivery(self, mailoutbox):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        def swept_while_sending(_message):
            assert _sweep_after_deadline(attempt) == _emails(uncertain=1)
            return 1

        with mock.patch("invoices.tasks.EmailMessage.send", autospec=True, side_effect=swept_while_sending):
            _send(invoice, attempt)

        attempt.refresh_from_db()
        invoice.refresh_from_db()
        assert (attempt.status, invoice.status) == (EmailLog.Status.SENT, InvoiceStatus.SENT)

    @pytest.mark.parametrize("error", [
        SMTPServerDisconnected("Connection unexpectedly closed"), TimeoutError("timed out"),
        # An unreadable reply, and one that says the server took it after all.
        SMTPDataError(-1, b"?"), SMTPDataError(251, b"will forward"), RuntimeError("backend bug"),
    ], ids=lambda error: f"{type(error).__name__}{getattr(error, 'smtp_code', '')}")
    def test_an_error_that_can_hide_an_accepted_email_is_not_retried(self, error):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        with (
            mock.patch("invoices.tasks.EmailMessage.send", side_effect=error),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=AssertionError("must not retry")),
        ):
            _send(invoice, attempt)

        log = EmailLog.objects.get()
        assert (log.status, log.error_message) == (EmailLog.Status.UNKNOWN, str(error))
        invoice.refresh_from_db()
        assert invoice.status == InvoiceStatus.APPROVED
        event = AuditEvent.objects.get(action_type="invoice.email_sent")
        assert (event.status, event.metadata_json["delivery"]) == (AuditEventStatus.FAILED, "unknown")

    def test_invalid_header_is_a_definite_failure_without_retry(self):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")
        with (
            mock.patch("invoices.tasks.EmailMessage.send", side_effect=ValueError("Invalid address")),
            mock.patch.object(send_invoice_email_task, "retry") as retry,
            pytest.raises(ValueError, match="Invalid address"),
        ):
            _send(invoice, attempt)

        retry.assert_not_called()
        assert invoice.email_logs.get().status == EmailLog.Status.FAILED

    @pytest.mark.parametrize("error", [
        REFUSED, SMTPSenderRefused(550, b"no", "sender@example.com"),
        SMTPRecipientsRefused({"recipient@example.com": (550, b"unknown user")}),
    ], ids=lambda error: type(error).__name__)
    def test_a_refused_email_is_tried_again(self, error):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        with (
            mock.patch("invoices.tasks.EmailMessage.send", side_effect=error),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=Retry()),
            pytest.raises(Retry),
        ):
            _send(invoice, attempt)

        attempt.refresh_from_db()
        assert attempt.status == EmailLog.Status.FAILED
        assert EmailLog.objects.filter(status=EmailLog.Status.PENDING, send_started_at=None).count() == 1

    def test_a_mail_server_that_cannot_be_reached_got_nothing(self, mailoutbox):
        """Reaching the server comes before the claim, so a kill there is certainly unsent as well."""
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        with (
            mock.patch(OPEN_CONNECTION, side_effect=TimeoutError("timed out")),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=Retry()),
            pytest.raises(Retry),
        ):
            _send(invoice, attempt)

        attempt.refresh_from_db()
        assert (attempt.status, attempt.send_started_at) == (EmailLog.Status.FAILED, None)
        assert EmailLog.objects.filter(status=EmailLog.Status.PENDING).count() == 1

    def test_a_second_copy_that_cannot_connect_leaves_the_sending_one_alone(self):
        """Closing the attempt and retrying would send the invoice twice."""
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        def claimed_by_the_first_copy(*_args):
            assert email_attempts.claim(attempt.pk, invoice=invoice, subject="Invoice")
            raise TimeoutError("timed out")

        with (
            mock.patch(OPEN_CONNECTION, side_effect=claimed_by_the_first_copy),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=AssertionError("must not retry")),
        ):
            _send(invoice, attempt)

        assert EmailLog.objects.get().status == EmailLog.Status.PENDING

    def test_a_slow_worker_sends_nothing_once_a_person_sent_again(self, mailoutbox):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        def sent_again_meanwhile(*_args):
            assert _sweep_after_deadline(attempt) == _emails(unsent=1)
            email_attempts.replace(invoice, "recipient@example.com")

        with mock.patch(OPEN_CONNECTION, side_effect=sent_again_meanwhile):
            _send(invoice, attempt)

        assert not mailoutbox

    def test_the_last_refusal_is_final(self):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")
        send_invoice_email_task.push_request(retries=send_invoice_email_task.max_retries)
        try:
            with mock.patch("invoices.tasks.EmailMessage.send", side_effect=REFUSED), pytest.raises(SMTPDataError):
                _send(invoice, attempt)
        finally:
            send_invoice_email_task.pop_request()

        assert EmailLog.objects.get().status == EmailLog.Status.FAILED

    def test_a_failed_audit_write_does_not_stop_the_retry(self):
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        with (
            mock.patch("invoices.tasks.EmailMessage.send", side_effect=REFUSED),
            mock.patch("invoices.tasks.record_audit_event", side_effect=RuntimeError("audit store unavailable")),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=Retry()) as retry,
            pytest.raises(Retry),
        ):
            _send(invoice, attempt)

        retry.assert_called_once()

    def test_a_refusal_after_the_sweep_does_not_retry(self):
        """A person already saw "unknown" and may have acted on it."""
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        def swept_then_refused(_message):
            _sweep_after_deadline(attempt)
            raise REFUSED

        with (
            mock.patch("invoices.tasks.EmailMessage.send", autospec=True, side_effect=swept_then_refused),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=AssertionError("must not retry")),
        ):
            _send(invoice, attempt)

        assert EmailLog.objects.get().status == EmailLog.Status.UNKNOWN

    @pytest.mark.parametrize(("newer", "sent"), [
        ({}, 0), ({"status": EmailLog.Status.UNKNOWN}, 0),
        ({"status": EmailLog.Status.SENT}, 0), ({"status": EmailLog.Status.FAILED}, 1), (None, 1),
    ], ids=["waiting", "unknown", "sent", "failed", "none"])
    def test_a_job_queued_before_the_upgrade_respects_newer_attempts(self, mailoutbox, newer, sent):
        invoice = _invoice(pdf=True)
        if newer is not None:
            _attempt(invoice, **{**newer, "pending_until": _ahead(hours=1)})

        send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")

        assert len(mailoutbox) == sent

    def test_a_manual_send_during_the_failure_replaces_the_automatic_retry(self):
        """Two open attempts would mean two emails once the server is back."""
        invoice = _invoice(pdf=True)
        attempt = email_attempts.replace(invoice, "recipient@example.com")
        manual = []

        def sent_by_hand(**kwargs):
            manual.append(email_attempts.replace(invoice, "recipient@example.com"))

        with (
            mock.patch("invoices.tasks.EmailMessage.send", autospec=True, side_effect=REFUSED),
            mock.patch("invoices.tasks.record_audit_event", side_effect=sent_by_hand),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=Retry()),
            pytest.raises(Retry),
        ):
            _send(invoice, attempt)

        assert list(EmailLog.objects.filter(status=EmailLog.Status.PENDING)) == manual

    def test_a_pdf_conflict_keeps_the_attempt_open_for_the_retry(self, mailoutbox):
        invoice = _invoice()
        attempt = email_attempts.replace(invoice, "recipient@example.com")

        with (
            mock.patch("invoices.pdf.save_invoice_pdf", side_effect=InvoicePdfSupersededError("changed")),
            mock.patch.object(send_invoice_email_task, "retry", side_effect=Retry()),
            pytest.raises(Retry),
        ):
            _send(invoice, attempt)

        attempt.refresh_from_db()
        assert (attempt.status, attempt.send_started_at) == (EmailLog.Status.PENDING, None)
        assert attempt.pending_until > _ahead(hours=3)
        invoice.pdf_file.save("invoice_test.pdf", ContentFile(b"PDF"), save=True)
        _send(invoice, attempt)
        assert len(mailoutbox) == 1

    @pytest.mark.parametrize("reason", ["render error", "archived", "no recipient"])
    def test_an_attempt_that_cannot_be_sent_is_closed(self, mailoutbox, reason):
        invoice = _invoice(email="" if reason == "no recipient" else "recipient@example.com", pdf=reason != "render error")
        attempt = email_attempts.replace(invoice, "" if reason == "no recipient" else "recipient@example.com")
        if reason == "archived":
            Participant.objects.filter(pk=invoice.participant_id).update(anonymized_at=timezone.now(), user=None)

        with mock.patch("invoices.pdf.save_invoice_pdf", side_effect=RuntimeError("boom")):
            if reason == "render error":
                with pytest.raises(RuntimeError, match="boom"):
                    _send(invoice, attempt)
            else:
                _send(invoice, attempt)

        attempt.refresh_from_db()
        assert attempt.status == EmailLog.Status.FAILED
        assert attempt.error_message
        assert not mailoutbox


class TestGenerationRuns:
    def _run(self, zev, **fields):
        return InvoiceGenerationRun.objects.create(zev=zev, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31), **{
            "alive_until": _ago(minutes=1), **fields,
        })

    def test_a_lost_run_is_reported_once(self, django_capture_on_commit_callbacks):
        zev = ZevFactory(owner=OwnerFactory())
        self._run(zev)

        with django_capture_on_commit_callbacks(execute=True):
            assert job_recovery.sweep()["generation_runs"] == 1
            assert job_recovery.sweep()["generation_runs"] == 0

        assert Notification.objects.get().type == "invoices.generation_failed"
        event = _event("invoice.generate_all")
        assert (event.zev_id, event.metadata_json["period_start"]) == (zev.pk, "2026-01-01")
        assert event.metadata_json["aborted"] is True

    def test_a_deactivated_community_is_settled_without_a_notification(self, django_capture_on_commit_callbacks):
        zev = ZevFactory(owner=OwnerFactory())
        self._run(zev)
        invoice = _invoice(zev, pdf_status=PENDING, pdf_pending_until=_ago(minutes=1))
        Zev.objects.filter(pk=zev.pk).update(disabled_at=timezone.now())

        with django_capture_on_commit_callbacks(execute=True):
            job_recovery.sweep()

        assert not Notification.objects.exists()
        assert not InvoiceGenerationRun.objects.exists()
        _event("invoice.generate_all")
        invoice.refresh_from_db()
        assert invoice.pdf_status == FAILED

    def test_one_sweep_covers_every_community(self):
        zevs = [ZevFactory(owner=OwnerFactory()) for _ in range(2)]
        for zev in zevs:
            self._run(zev)
            _attempt(_invoice(zev, pdf_status=PENDING, pdf_pending_until=_ago(minutes=1)))

        counts = job_recovery.sweep()

        assert (counts["generation_runs"], counts["invoice_pdfs"], counts["emails"]["unsent"]) == (2, 2, 2)
        assert set(AuditEvent.objects.values_list("zev_id", flat=True)) == {zev.pk for zev in zevs}

    def test_a_failed_audit_write_does_not_stop_the_sweep(self):
        invoices = [_invoice(pdf_status=PENDING, pdf_pending_until=_ago(minutes=1)) for _ in range(2)]
        with mock.patch("invoices.job_recovery.record_audit_event", side_effect=RuntimeError("audit store unavailable")):
            assert job_recovery.sweep()["invoice_pdfs"] == 2
        assert Invoice.objects.filter(pk__in=[i.pk for i in invoices], pdf_status=FAILED).count() == 2

    def test_progress_moves_the_deadline_and_the_end_removes_the_run(self):
        zev = ZevFactory(owner=OwnerFactory())
        invoice = _invoice(zev, status=InvoiceStatus.DRAFT)
        run = self._run(zev, alive_until=_ahead(seconds=5))
        seen = []

        def generate(*_args, on_progress):
            on_progress()
            seen.append(InvoiceGenerationRun.objects.get(pk=run.pk).alive_until)
            return [invoice], []

        def render(*_args, **_kwargs):
            seen.append(InvoiceGenerationRun.objects.filter(pk=run.pk).exists())

        with (
            mock.patch("invoices.engine.generate_invoices_for_zev", side_effect=generate),
            mock.patch("invoices.pdf.save_invoice_pdf", side_effect=render),
        ):
            generate_zev_invoices_task(str(zev.pk), *JANUARY, str(run.pk))

        assert seen[0] > _ahead(minutes=29)
        assert seen[1] is True
        assert not InvoiceGenerationRun.objects.exists()

    @pytest.mark.parametrize("dies_in", ["invoices.engine.generate_invoices_for_zev", "invoices.tasks._render_pdfs"])
    def test_a_batch_that_reports_its_own_failure_is_not_reported_again(self, dies_in):
        zev = ZevFactory(owner=OwnerFactory())
        run = self._run(zev)
        with mock.patch(dies_in, side_effect=TimeoutError("deadline")), pytest.raises(TimeoutError):
            generate_zev_invoices_task(str(zev.pk), *JANUARY, str(run.pk))

        assert job_recovery.sweep()["generation_runs"] == 0
        assert AuditEvent.objects.filter(action_type="invoice.generate_all").count() == 1

    def test_a_run_that_was_reported_lost_no_longer_starts(self):
        """Managers were told to generate again; a late batch would replace those drafts."""
        zev = ZevFactory(owner=OwnerFactory())
        run = self._run(zev)
        assert job_recovery.sweep()["generation_runs"] == 1

        with mock.patch("invoices.engine.generate_invoices_for_zev") as generate:
            generate_zev_invoices_task(str(zev.pk), *JANUARY, str(run.pk))

        generate.assert_not_called()

    def test_an_outcome_that_cannot_be_recorded_leaves_the_run_to_the_sweep(self):
        zev = ZevFactory(owner=OwnerFactory())
        run = self._run(zev)
        with (
            mock.patch("invoices.tasks.record_audit_event", side_effect=RuntimeError("audit store unavailable")),
            pytest.raises(RuntimeError, match="audit store"),
        ):
            generate_zev_invoices_task(str(zev.pk), *JANUARY, str(run.pk))

        InvoiceGenerationRun.objects.update(alive_until=_ago(minutes=1))
        assert job_recovery.sweep()["generation_runs"] == 1


def test_the_sweep_is_scheduled():
    entry = settings.CELERY_BEAT_SCHEDULE["sweep-interrupted-invoice-jobs"]
    assert entry["task"] == sweep_interrupted_invoice_jobs.name
    assert entry["schedule"] < job_recovery.RUNNING_FOR.total_seconds()
