"""Email delivery, skipped sends, failure logs, retries and invoice status transitions."""

from datetime import date
from decimal import Decimal
import json
import logging
from smtplib import SMTPDataError
from unittest import mock

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import DataError
from django.db.migrations.exceptions import IrreversibleError
from django.utils import timezone

from audit.models import AuditEvent, AuditEventSource, AuditEventStatus
from config.logging import Event, SafeFormatter
from invoices import email_attempts
from invoices.models import EmailLog, EmailTemplate, Invoice, InvoiceStatus
from invoices.pdf import InvoicePdfSupersededError
from invoices.serializers import EmailLogSerializer
from invoices.tasks import send_invoice_email_task
from invoices.workflow import InvoicePaymentError
from testing import factories
from testing.migrations import MigrationTestCase
from zev.models import Participant

pytestmark = pytest.mark.django_db


def _approved_invoice_with_pdf(*, email="recipient@example.com"):
    participant = factories.ParticipantFactory(email=email)
    invoice = factories.InvoiceFactory(
        zev=participant.zev,
        participant=participant,
        status=InvoiceStatus.APPROVED,
        total_chf=Decimal("42.00"),
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )
    invoice.pdf_file.save("invoice_test.pdf", ContentFile(b"PDF"), save=True)
    return invoice


def test_missing_invoice_returns_without_error():
    # A random UUID that does not correspond to any invoice.
    send_invoice_email_task.run("00000000-0000-0000-0000-000000000000")
    # No EmailLog should be created and no exception raised.
    assert EmailLog.objects.count() == 0


def test_superseded_pdf_retries_before_sending(mailoutbox):
    invoice = factories.InvoiceFactory(status=InvoiceStatus.APPROVED)
    with (
        mock.patch("invoices.pdf.save_invoice_pdf", side_effect=InvoicePdfSupersededError("changed")),
        mock.patch.object(send_invoice_email_task, "retry", side_effect=RuntimeError("retried")) as retry,
    ):
        with pytest.raises(RuntimeError, match="retried"):
            send_invoice_email_task.run(str(invoice.pk))

    retry.assert_called_once()
    assert len(mailoutbox) == 0
    assert not EmailLog.objects.filter(invoice=invoice).exists()
    assert not AuditEvent.objects.filter(action_type="invoice.email_task").exists()


def test_exhausted_pdf_conflicts_record_a_failed_audit_event(mailoutbox):
    invoice = factories.InvoiceFactory(status=InvoiceStatus.APPROVED)
    with mock.patch(
        "invoices.pdf.save_invoice_pdf", side_effect=InvoicePdfSupersededError("changed"),
    ):
        send_invoice_email_task.push_request(retries=send_invoice_email_task.max_retries)
        try:
            with pytest.raises(InvoicePdfSupersededError, match="changed"):
                send_invoice_email_task.run(str(invoice.pk))
        finally:
            send_invoice_email_task.pop_request()

    event = AuditEvent.objects.get(action_type="invoice.email_task")
    assert event.status == AuditEventStatus.FAILED
    assert event.source == AuditEventSource.CELERY
    assert event.target_id == str(invoice.pk)
    assert event.zev_id == invoice.zev_id
    assert "PDF" in event.summary
    assert len(mailoutbox) == 0
    assert not EmailLog.objects.filter(invoice=invoice).exists()
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.APPROVED
    assert invoice.sent_at is None


def test_deletion_during_pdf_generation_skips_email(mailoutbox):
    invoice = factories.InvoiceFactory(status=InvoiceStatus.APPROVED)
    with mock.patch("invoices.pdf.save_invoice_pdf", side_effect=Invoice.DoesNotExist):
        send_invoice_email_task.run(str(invoice.pk))

    assert len(mailoutbox) == 0
    assert not EmailLog.objects.filter(invoice=invoice).exists()


@pytest.mark.parametrize("archive_at", ["before_task", "during_render", "during_failed_render"])
def test_archived_membership_skips_retry_without_logging_the_recipient(mailoutbox, archive_at):
    invoice = factories.InvoiceFactory(status=InvoiceStatus.PAID)

    def archive(*args):
        Participant.objects.filter(pk=invoice.participant_id).update(anonymized_at=timezone.now(), user=None)
        if archive_at == "during_failed_render":
            raise InvoicePaymentError("Invalid payment reference.")

    if archive_at == "before_task":
        archive()
    with mock.patch("invoices.pdf.save_invoice_pdf", side_effect=archive):
        send_invoice_email_task.run(str(invoice.pk), "old@example.com")

    event = AuditEvent.objects.get(action_type="invoice.email_task")
    assert event.status == AuditEventStatus.DENIED
    assert event.metadata_json["reason"] == "already_anonymized"
    assert "old@example.com" not in str((event.summary, event.metadata_json))
    assert not mailoutbox
    assert not EmailLog.objects.filter(invoice=invoice).exists()


def test_no_recipient_skips_and_logs_failed(mailoutbox):
    participant = factories.ParticipantFactory(email="")
    invoice = factories.InvoiceFactory(
        zev=participant.zev,
        participant=participant,
        status=InvoiceStatus.APPROVED,
    )
    invoice.pdf_file.save("invoice_test.pdf", ContentFile(b"PDF"), save=True)

    send_invoice_email_task.run(str(invoice.pk))

    # No email sent, and no EmailLog record created (skip happens before logging).
    assert len(mailoutbox) == 0
    assert EmailLog.objects.filter(invoice=invoice).count() == 0
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.APPROVED  # unchanged


def test_successful_send_records_sent_log_and_transitions_status(mailoutbox, caplog):
    invoice = _approved_invoice_with_pdf()

    with caplog.at_level(logging.INFO, logger="invoices.tasks"):
        send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")

    assert len(mailoutbox) == 1
    log = EmailLog.objects.get(invoice=invoice)
    assert log.status == EmailLog.Status.SENT
    assert log.sent_at is not None
    assert log.recipient == "recipient@example.com"
    record, = [record for record in caplog.records if record.msg is Event.EMAIL_SENT]
    line = SafeFormatter("json").format(record)
    assert log.recipient not in line
    assert invoice.invoice_number not in line
    fields = json.loads(line)["openzev"]
    assert fields["invoice_id"] == str(invoice.pk)
    assert fields["zev_id"] == str(invoice.zev_id)
    assert fields["email_log_id"] == str(log.pk)

    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT
    assert invoice.sent_at is not None


def test_send_failure_marks_log_failed_and_retries():
    invoice = _approved_invoice_with_pdf()

    # Force the send to fail and the retry to raise so we can assert on it.
    with mock.patch(
        "invoices.tasks.EmailMessage.send", side_effect=SMTPDataError(451, b"smtp down")
    ), mock.patch.object(
        send_invoice_email_task, "retry", side_effect=RuntimeError("retried")
    ) as retry_mock:
        with pytest.raises(RuntimeError):
            send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")

    log = EmailLog.objects.get(invoice=invoice, status=EmailLog.Status.FAILED)
    assert "smtp down" in log.error_message
    # The next attempt is on record while it waits, so a manual send replaces it.
    waiting = EmailLog.objects.get(invoice=invoice, status=EmailLog.Status.PENDING)
    assert waiting.send_started_at is None
    retry_mock.assert_called_once_with(
        exc=mock.ANY, countdown=60, args=(str(invoice.pk), "recipient@example.com", str(waiting.pk)), kwargs={},
    )

    invoice.refresh_from_db()
    # Status must NOT advance to SENT on failure.
    assert invoice.status == InvoiceStatus.APPROVED


def test_bookkeeping_failure_after_successful_send_does_not_retry_or_resend(mailoutbox):
    """#576 reproduction: SMTP succeeds, then record_email_delivery raises
    (standing in for any post-delivery database write failing). The message
    already went out — that must not be retried (a retry resends it) or
    reported as an SMTP failure, and the task must still complete rather
    than propagate the bookkeeping error as if the send itself had failed.
    """
    invoice = _approved_invoice_with_pdf()

    with mock.patch(
        "invoices.workflow.record_email_delivery", side_effect=RuntimeError("db down"),
    ), mock.patch.object(
        send_invoice_email_task, "retry", side_effect=AssertionError("must not retry a delivered email"),
    ) as retry_mock:
        # Completes without raising: a bookkeeping failure is caught and
        # logged/audited here, not left to propagate as a task failure.
        send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")

    retry_mock.assert_not_called()
    # Exactly one email actually went out — no duplicate.
    assert len(mailoutbox) == 1

    log = EmailLog.objects.get(invoice=invoice)
    # The send genuinely succeeded — the log must say so, not FAILED, both
    # because it's true and because a FAILED log is what "Retry email" acts
    # on: mislabelling it would let an operator trigger the actual resend
    # this fix exists to prevent.
    assert log.status == EmailLog.Status.SENT
    assert log.sent_at is not None
    assert log.error_message == ""

    # record_email_delivery never committed, so the invoice status is a
    # visible, correctable gap rather than silently wrong data — the same
    # place it would be if this task had never run.
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.APPROVED
    assert invoice.sent_at is None

    event = AuditEvent.objects.filter(action_type="invoice.email_sent").latest("created_at")
    assert event.status == AuditEventStatus.FAILED
    assert "sent" in event.summary.lower()
    assert "db down" in event.summary
    assert event.metadata_json.get("delivered") is True


def test_draft_invoice_stays_draft_after_send(mailoutbox):
    """Only APPROVED invoices transition to SENT; a DRAFT keeps its status."""
    participant = factories.ParticipantFactory(email="draft@example.com")
    invoice = factories.InvoiceFactory(
        zev=participant.zev,
        participant=participant,
        status=InvoiceStatus.DRAFT,
    )
    invoice.pdf_file.save("invoice_test.pdf", ContentFile(b"PDF"), save=True)

    send_invoice_email_task.run(str(invoice.pk), "draft@example.com")

    assert len(mailoutbox) == 1
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.DRAFT
    assert invoice.sent_at is not None


@pytest.mark.parametrize(
    ("language", "subject_start", "body_start"),
    [("de", "Rechnung ", "Guten Tag"), ("fr", "Facture ", "Bonjour"), ("it", "Fattura ", "Buongiorno"), ("en", "Invoice ", "Dear")],
)
def test_shipped_default_follows_the_zev_invoice_language(mailoutbox, language, subject_start, body_start):
    invoice = _approved_invoice_with_pdf()
    invoice.zev.invoice_language = language
    invoice.zev.save(update_fields=["invoice_language"])

    send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")

    assert mailoutbox[0].subject.startswith(subject_start)
    assert mailoutbox[0].body.startswith(body_start)
    assert "{" not in mailoutbox[0].subject + mailoutbox[0].body


def test_overrides_apply_to_every_language(mailoutbox):
    invoice = _approved_invoice_with_pdf()
    invoice.zev.invoice_language = "de"
    invoice.zev.save(update_fields=["invoice_language"])
    EmailTemplate.objects.create(template_key="invoice_email", subject="Global {invoice_number}", body="Global body")

    send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")
    assert mailoutbox[0].subject.startswith("Global ")

    invoice.zev.email_subject_template = "Mine {invoice_number}"
    invoice.zev.save(update_fields=["email_subject_template"])
    send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")
    assert mailoutbox[1].subject.startswith("Mine ")


@pytest.mark.parametrize("override", ["global", "zev"])
def test_invoice_email_sends_and_logs_the_full_expanded_subject(mailoutbox, override):
    invoice = _approved_invoice_with_pdf()
    template = "Bill: " + " ".join(["{zev_name}"] * 45)
    invoice.zev.name = "Sonnenhof Zürich"
    invoice.zev.email_subject_template = template if override == "zev" else ""
    invoice.zev.save(update_fields=["name", "email_subject_template"])
    EmailTemplate.objects.create(
        template_key="invoice_email", subject=template if override == "global" else "Global", body="Invoice attached.",
    )
    expected = template.replace("{zev_name}", invoice.zev.name)
    assert len(template) == 500 < len(expected)
    attempt = email_attempts.replace(invoice, invoice.participant.email)

    with mock.patch.object(send_invoice_email_task, "retry", side_effect=AssertionError("must not retry")):
        send_invoice_email_task.run(str(invoice.pk), attempt.recipient, str(attempt.pk))

    assert [message.subject for message in mailoutbox] == [expected]
    log = invoice.email_logs.get()
    # SQLite alone would accept an overlong value in a varchar(500) column.
    log.full_clean()
    assert log.pk == attempt.pk and log.status == EmailLog.Status.SENT
    assert log.subject == EmailLogSerializer(log).data["subject"] == expected
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.SENT


@pytest.mark.parametrize("line_break", ["\r", "\n", "\r\n"])
def test_multiline_rendered_subject_fails_before_connection_or_claim(mailoutbox, line_break):
    invoice = _approved_invoice_with_pdf()
    invoice.zev.name = f"Sonnenhof{line_break}Zürich"
    invoice.zev.email_subject_template = "Invoice from {zev_name}"
    invoice.zev.save(update_fields=["name", "email_subject_template"])
    attempt = email_attempts.replace(invoice, invoice.participant.email)

    with (
        mock.patch("django.core.mail.backends.locmem.EmailBackend.open") as connect,
        mock.patch.object(send_invoice_email_task, "retry") as retry,
        pytest.raises(ValueError, match="line break"),
    ):
        send_invoice_email_task.run(str(invoice.pk), attempt.recipient, str(attempt.pk))

    connect.assert_not_called()
    retry.assert_not_called()
    assert not mailoutbox
    log = invoice.email_logs.get()
    assert (log.status, log.send_started_at) == (EmailLog.Status.FAILED, None)
    assert log.error_code == EmailLog.ErrorCode.INVALID_SUBJECT
    assert log.error_message == "The invoice email subject contains a line break."


@pytest.mark.parametrize("error", [DataError("value too long"), ValidationError("invalid field"), ValueError("NUL byte")])
def test_claim_data_errors_fail_once_before_sending(mailoutbox, error):
    invoice = _approved_invoice_with_pdf()
    attempt = email_attempts.replace(invoice, invoice.participant.email)
    with (
        mock.patch.object(email_attempts, "claim", side_effect=error),
        mock.patch.object(send_invoice_email_task, "retry") as retry,
        pytest.raises(type(error)),
    ):
        send_invoice_email_task.run(str(invoice.pk), attempt.recipient, str(attempt.pk))

    retry.assert_not_called()
    assert not mailoutbox
    log = invoice.email_logs.get()
    assert (log.status, log.send_started_at, log.sent_at) == (EmailLog.Status.FAILED, None, None)
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.APPROVED


class EmailLogMigrationTests(MigrationTestCase):
    def test_rollback_preserves_complete_subjects(self):
        before = [("invoices", "0041_encrypt_invoice_links")]
        invoice = factories.InvoiceFactory()
        log = EmailLog.objects.create(invoice=invoice, recipient=invoice.participant.email, subject="ü" * 500 + " ")
        with self.assertRaisesMessage(IrreversibleError, "500"):
            self.migrate(before)
        log.refresh_from_db()
        self.assertEqual(log.subject, "ü" * 500 + " ")

        log.subject = "ü" * 500
        log.save(update_fields=["subject"])
        previous = self.migrate(before).get_model("invoices", "EmailLog")
        self.assertEqual(previous.objects.get(pk=log.pk).subject, log.subject)


def test_a_broken_template_falls_back_to_the_default_in_the_invoice_language(mailoutbox):
    invoice = _approved_invoice_with_pdf()
    invoice.zev.invoice_language = "fr"
    invoice.zev.email_subject_template = "{unknown_field}"
    invoice.zev.save(update_fields=["invoice_language", "email_subject_template"])

    send_invoice_email_task.run(str(invoice.pk), "recipient@example.com")

    assert mailoutbox[0].subject.startswith("Facture ")
    assert "votre facture d’électricité" in mailoutbox[0].body
    assert "Montant à payer : CHF" in mailoutbox[0].body
