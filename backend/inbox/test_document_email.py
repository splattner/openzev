"""The optional email for a delivered document (SPEC-2026-11-participant-document-inbox §6.5)."""

import json
from unittest import mock

from celery import Celery
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError, transaction
from django.test import TestCase, TransactionTestCase
from kombu.exceptions import OperationalError as BrokerError
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent, AuditEventSource, AuditEventStatus
from config.logging import SafeFormatter
from inbox.emails import queue_document_emails
from inbox.models import DeliveredDocument, DocumentKind
from inbox.services import deliver, withdraw
from inbox.tasks import send_document_email_task
from inbox.test_helpers import PDF, make_contract_issue
from invoices.models import EmailTemplate
from invoices.test_helpers import make_participant, make_zev
from notifications.models import Notification
from testing.helpers import authenticate, make_user
from testing.openapi import validate_json_response

UPLOAD = "/api/v1/inbox/documents/"
TARIFFS = "/api/v1/inbox/issue/tariff-overview/"
CONTRACT = "/api/v1/inbox/documents/deliver-contract/"


def formatted_events(logs):
    formatter = SafeFormatter("json")
    return [json.loads(formatter.format(record)) for record in logs.records]


class DocumentEmailBase(TestCase):
    def setUp(self):
        self.owner = make_user("inbox_em_owner", UserRole.USER)
        self.zev = make_zev(self.owner)
        self.account = make_user("inbox_em_account", UserRole.USER)
        self.anna = make_participant(self.zev, user=self.account, first="Anna", last="A")
        self.ben = make_participant(self.zev, first="Ben", last="B")
        self.client = APIClient()
        authenticate(self.client, self.owner)

    def upload(self, **extra):
        with self.captureOnCommitCallbacks(execute=True), mock.patch("inbox.uploads._check_structure"):
            return self.client.post(
                UPLOAD,
                {"zev": str(self.zev.pk), "title": "House rules", "file": SimpleUploadedFile("r.pdf", PDF), **extra},
                format="multipart",
            )

    def emailed_audit(self):
        return AuditEvent.objects.filter(action_type="inbox.document.emailed")


class NotifyFlagTests(DocumentEmailBase):
    def test_nothing_is_emailed_unless_asked(self):
        response = self.upload()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(mail.outbox, [])
        body = response.json()
        self.assertEqual((body["emailed"], body["without_email"]), (0, 0))
        self.assertEqual(body["email_queue_unconfirmed"], [])
        self.assertEqual(body["email_queue_skipped"], [])

    def test_notify_emails_every_recipient_with_an_address(self):
        response = self.upload(notify="true")

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual((body["delivered"], body["emailed"], body["without_email"]), (2, 2, 0))
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["anna@example.com", "ben@example.com"])

    def test_a_participant_without_an_address_is_counted_not_emailed(self):
        self.ben.party.email = ""
        self.ben.party.save()

        body = self.upload(notify="true").json()

        self.assertEqual((body["emailed"], body["without_email"]), (1, 1))
        self.assertEqual([m.to[0] for m in mail.outbox], ["anna@example.com"])

    def test_the_email_links_to_the_inbox_and_carries_no_attachment(self):
        self.upload(notify="true", audience="selected", participant_ids=[str(self.anna.pk)])

        message = mail.outbox[0]
        self.assertIn("House rules", message.subject)
        self.assertIn("/me/documents", message.body)
        self.assertEqual(message.attachments, [])

    def test_the_default_text_follows_the_zevs_language(self):
        self.zev.invoice_language = "de"
        self.zev.save()

        self.upload(notify="true", audience="selected", participant_ids=[str(self.anna.pk)])

        self.assertIn("Neues Dokument", mail.outbox[0].subject)
        self.assertIn("Guten Tag Anna", mail.outbox[0].body)

    def test_a_saved_template_replaces_the_default_for_every_language(self):
        EmailTemplate.objects.create(
            template_key="document_delivered", subject="{title} for {participant_name}", body="Read it: {inbox_url}"
        )

        self.upload(notify="true", audience="selected", participant_ids=[str(self.anna.pk)])

        self.assertEqual(mail.outbox[0].subject, "House rules for Anna A")
        self.assertTrue(mail.outbox[0].body.startswith("Read it: http"))

    def test_a_broken_saved_template_falls_back_to_the_default(self):
        EmailTemplate.objects.create(template_key="document_delivered", subject="{nope}", body="{nope}")

        with self.assertLogs("inbox.emails", level="WARNING") as logs:
            self.upload(notify="true", audience="selected", participant_ids=[str(self.anna.pk)])

        self.assertIn("House rules", mail.outbox[0].subject)
        document_id = str(DeliveredDocument.objects.get().pk)
        for entry in formatted_events(logs):
            self.assertEqual(entry["event"]["action"], "document-email-template-fallback")
            self.assertEqual(entry["openzev"]["document_id"], document_id)
            self.assertEqual(entry["error"], {"type": "KeyError"})
            self.assertNotIn("nope", str(entry))

    def test_the_tariff_overview_emails_too(self):
        with self.captureOnCommitCallbacks(execute=True):
            body = self.client.post(TARIFFS, {"zev": str(self.zev.pk), "notify": True}, format="json").json()
        self.assertEqual(body["emailed"], 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_a_contract_delivered_twice_is_emailed_once(self):
        issue = make_contract_issue(self.anna, self.owner)
        for _ in range(2):
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(CONTRACT, {"contract_issue": str(issue.pk), "notify": True}, format="json")
        self.assertEqual(len(mail.outbox), 1)

    def test_a_refused_delivery_emails_nobody(self):
        response = self.upload(notify="true", audience="selected", participant_ids=["00000000-0000-0000-0000-000000000000"])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(mail.outbox, [])


class QueueFailureTests(TransactionTestCase):
    """Let the upload commit and run its callbacks before the API builds the response."""

    def upload(self):
        owner = make_user("queue_owner", UserRole.USER)
        zev = make_zev(owner)
        self.account = make_user("queue_account", UserRole.USER)
        make_participant(zev, user=self.account, first="Anna", last="A")
        make_participant(zev, first="Ben", last="B")
        client = APIClient()
        authenticate(client, owner)
        return client.post(
            UPLOAD,
            {"zev": str(zev.pk), "title": "Rules", "file": SimpleUploadedFile("rules.pdf", PDF), "notify": "true"},
            format="multipart",
        )

    def test_a_queue_error_keeps_the_delivery_and_continues_with_the_next_recipient(self):
        with (
            mock.patch.object(
                send_document_email_task, "apply_async", side_effect=[OSError("anna@example.com"), None],
            ) as publish,
            self.assertLogs("inbox.emails", level="ERROR") as logs,
        ):
            response = self.upload()

        self.assertEqual(response.status_code, 201)
        validate_json_response(response)
        body = response.json()
        failed, queued = [call.kwargs["args"][0] for call in publish.call_args_list]
        self.assertTrue(all(call.kwargs["retry"] is False for call in publish.call_args_list))
        self.assertEqual((body["delivered"], body["emailed"], body["without_email"]), (2, 1, 0))
        self.assertEqual(body["email_queue_unconfirmed"], [failed])
        self.assertEqual({str(row.pk) for row in DeliveredDocument.objects.all()}, {failed, queued})
        self.assertTrue(Notification.objects.filter(recipient=self.account, type="document.delivered").exists())
        event = AuditEvent.objects.get(action_type="inbox.document.emailed")
        self.assertEqual((event.target_id, event.status, event.source), (failed, AuditEventStatus.FAILED, AuditEventSource.API))
        self.assertEqual((event.metadata_json["stage"], event.metadata_json["error"]), ("queue", "OSError"))
        [entry] = formatted_events(logs)
        self.assertEqual(entry["event"]["action"], "document-email-queue-unconfirmed")
        self.assertEqual(entry["openzev"]["document_id"], failed)
        self.assertEqual(entry["error"], {"type": "OSError"})
        self.assertNotIn("anna@example.com", str((entry, logs.output, event.summary, event.metadata_json)))

    def test_a_broker_setup_failure_reports_only_the_error_class_and_skipped_count(self):
        with (
            mock.patch.object(send_document_email_task.app, "connection_for_write", side_effect=BrokerError("private URL")),
            self.assertLogs("inbox.emails", level="ERROR") as logs,
        ):
            response = self.upload()

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["emailed"], 0)
        self.assertEqual(body["email_queue_unconfirmed"], [])
        self.assertEqual(set(body["email_queue_skipped"]), {str(row.pk) for row in DeliveredDocument.objects.all()})
        failure, skipped = formatted_events(logs)
        self.assertEqual(failure["event"]["action"], "document-email-broker-failed")
        self.assertEqual(failure["error"], {"type": BrokerError.__name__})
        self.assertEqual(skipped["event"]["action"], "document-email-queue-skipped")
        self.assertEqual(skipped["openzev"]["omitted"], 2)
        self.assertNotIn("private URL", str((failure, skipped, logs.output)))

    def test_broker_outage_stops_the_batch_without_requesting_results(self):
        # Exercise Celery's non-eager path without connecting to a broker.
        app = self.enterContext(Celery("document_test", broker="memory://", set_as_current=False))

        @app.task(name="test.notify", shared=False)
        def task(document_id):
            pass

        with (
            mock.patch("inbox.tasks.send_document_email_task", task),
            mock.patch.object(app, "connection_for_write", wraps=app.connection_for_write) as connect,
            mock.patch.object(app.backend, "on_task_call") as request_result,
            mock.patch("kombu.messaging.Producer.publish", autospec=True, side_effect=BrokerError("offline")) as publish,
            self.assertLogs("inbox.emails", level="ERROR"),
        ):
            response = self.upload()

        self.assertEqual(response.status_code, 201)
        validate_json_response(response)
        body = response.json()
        self.assertEqual((body["delivered"], body["emailed"]), (2, 0))
        publish.assert_called_once()
        self.assertIs(publish.call_args.kwargs["retry"], False)
        request_result.assert_not_called()
        # Celery also calls connection_for_write() for its event dispatcher.
        # Check the connection used by the producer that attempted publication.
        transport_options = {
            "max_retries": 0, "socket_connect_timeout": 1, "socket_timeout": 1, "retry_on_timeout": False,
        }
        connect.assert_any_call(connect_timeout=1, transport_options=transport_options)
        producer, message = publish.call_args.args
        self.assertEqual(producer.connection.connect_timeout, 1)
        self.assertEqual(producer.connection.transport_options, transport_options)
        [attempted] = body["email_queue_unconfirmed"]
        [skipped] = body["email_queue_skipped"]
        self.assertEqual(message[0], (attempted,))
        self.assertEqual({attempted, skipped}, {str(row.pk) for row in DeliveredDocument.objects.all()})
        events = AuditEvent.objects.filter(action_type="inbox.document.emailed")
        self.assertEqual(events.get(target_id=skipped).metadata_json["error"], "DocumentEmailQueueSkipped")

    def test_a_slow_broker_cannot_start_another_publish_after_the_deadline(self):
        with (
            mock.patch("inbox.emails.monotonic", side_effect=[100, 100, 106]),
            mock.patch.object(send_document_email_task, "apply_async") as publish,
            self.assertLogs("inbox.emails", level="ERROR"),
        ):
            response = self.upload()

        self.assertEqual(response.status_code, 201)
        publish.assert_called_once()
        body = response.json()
        self.assertEqual((body["delivered"], body["emailed"]), (2, 1))
        self.assertEqual(body["email_queue_unconfirmed"], [])
        [skipped] = body["email_queue_skipped"]
        self.assertNotEqual(skipped, publish.call_args.kwargs["args"][0])


class SendTaskTests(DocumentEmailBase):
    def document(self, **extra):
        document, _ = deliver(
            participant=self.anna, kind=DocumentKind.OPERATOR, title="Notice", body=b"%PDF-1.7\n",
            file_name="n.pdf", delivered_by=self.owner, **extra,
        )
        return document

    def test_a_send_is_audited_without_the_address(self):
        document = self.document()

        self.assertTrue(send_document_email_task.run(str(document.pk)))

        event = self.emailed_audit().get()
        self.assertEqual((event.status, event.target_id), (AuditEventStatus.SUCCESS, str(document.pk)))
        self.assertNotIn("anna@example.com", str(event.metadata_json) + event.summary)

    def test_audit_failure_does_not_retry_send(self):
        document = self.document()
        with (
            # Put the address in the exception text to check that the log omits it.
            mock.patch("inbox.emails._audit", side_effect=OperationalError(self.anna.email)) as audit,
            mock.patch.object(send_document_email_task, "retry", side_effect=AssertionError("Unexpected retry")),
            self.assertLogs("inbox.emails", level="ERROR") as logs,
        ):
            sent = send_document_email_task.run(str(document.pk))

        self.assertTrue(sent)
        self.assertEqual([message.to for message in mail.outbox], [[self.anna.email]])
        audit.assert_called_once()
        self.assertFalse(self.emailed_audit().exists())
        [record] = logs.records
        log = SafeFormatter("plain").format(record)
        self.assertIn("Document email sent but recording delivery failed", log)
        self.assertIn(f"document_id={document.pk}", log)
        self.assertIn("exception_type=OperationalError", log)
        self.assertNotIn(self.anna.email, log)

    def test_a_withdrawn_document_is_not_emailed(self):
        document = self.document()
        withdraw(document, self.owner)

        self.assertFalse(send_document_email_task.run(str(document.pk)))
        self.assertEqual(mail.outbox, [])

    def test_an_unknown_document_is_ignored(self):
        self.assertFalse(send_document_email_task.run("00000000-0000-0000-0000-000000000000"))

    def test_an_invoice_is_never_emailed_from_here(self):
        document = self.document()
        DeliveredDocument.objects.filter(pk=document.pk).update(kind=DocumentKind.INVOICE)
        document.refresh_from_db()
        self.assertEqual(queue_document_emails([document]), (0, 0, [], []))

    def test_deferred_queue_and_audit_failures_do_not_stop_later_recipients(self):
        first, second = self.document(), self.document()
        with (
            mock.patch.object(send_document_email_task, "apply_async", side_effect=[OSError(self.anna.email), None]) as publish,
            mock.patch("inbox.emails._audit", side_effect=OperationalError("database unavailable")),
            self.assertLogs("inbox.emails", level="ERROR") as logs,
            self.captureOnCommitCallbacks(execute=True),
        ):
            queue_document_emails([first, second])
            publish.assert_not_called()
        self.assertEqual(publish.call_args_list, [
            mock.call(args=(str(row.pk),), connection=mock.ANY, retry=False, ignore_result=True)
            for row in (first, second)
        ])
        self.assertNotIn(self.anna.email, str(logs.output))
        self.assertNotIn("database unavailable", str(logs.output))

    def test_rolled_back_deliveries_never_queue_email(self):
        with mock.patch.object(send_document_email_task, "apply_async") as publish, self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                queue_document_emails([self.document()])
                transaction.set_rollback(True)
        publish.assert_not_called()

    def test_a_failing_send_retries_and_audits_once_when_it_gives_up(self):
        document = self.document()
        with mock.patch("inbox.emails.EmailMessage.send", side_effect=OSError("550 anna@example.com rejected")):
            with mock.patch.object(send_document_email_task, "retry", side_effect=RuntimeError("retried")) as retry:
                with self.assertRaises(RuntimeError):
                    send_document_email_task.run(str(document.pk))
                retry.assert_called_once()
                self.assertEqual(self.emailed_audit().count(), 0)

                with mock.patch.object(type(send_document_email_task.request), "retries", 3, create=True):
                    self.assertFalse(send_document_email_task.run(str(document.pk)))

        event = self.emailed_audit().get()
        self.assertEqual(event.status, AuditEventStatus.FAILED)
        self.assertEqual(event.metadata_json["error"], "OSError")
        self.assertNotIn("anna@example.com", str(event.metadata_json) + event.summary)

    def test_a_zero_send_result_retries_and_audits_failure(self):
        document = self.document()
        with mock.patch("inbox.emails.EmailMessage.send", return_value=0) as send:
            sent = send_document_email_task.apply(args=(str(document.pk),)).get()

        self.assertFalse(sent)
        self.assertEqual(send.call_count, send_document_email_task.max_retries + 1)
        self.assertEqual(mail.outbox, [])
        event = self.emailed_audit().get()
        self.assertEqual(event.status, AuditEventStatus.FAILED)
        self.assertEqual(event.metadata_json["error"], "DocumentEmailNotSent")

    def test_invalid_headers_and_unknown_send_results_are_not_retried(self):
        for outcome, error in [(ValueError("invalid header"), "ValueError"), (True, "DocumentEmailUnconfirmed")]:
            document = self.document()
            with (
                mock.patch("inbox.emails.EmailMessage.send", side_effect=[outcome]) as send,
                mock.patch.object(send_document_email_task, "retry") as retry,
            ):
                self.assertFalse(send_document_email_task.run(str(document.pk)))
            retry.assert_not_called()
            send.assert_called_once()
            self.assertEqual(self.emailed_audit().get(target_id=str(document.pk)).metadata_json["error"], error)

    def test_celery_retry_logs_omit_the_send_error_text(self):
        document = self.document()
        with (
            mock.patch("inbox.emails.EmailMessage.send", side_effect=[OSError(self.anna.email), 1]),
            self.assertLogs("celery.app.trace", level="INFO") as logs,
        ):
            sent = send_document_email_task.apply(args=(str(document.pk),)).get()

        self.assertTrue(sent)
        log = "\n".join(logs.output)
        self.assertIn("OSError", log)
        self.assertNotIn(self.anna.email, log)

    def test_failure_audit_logs_omit_both_error_messages(self):
        document = self.document()
        with (
            mock.patch("inbox.emails.EmailMessage.send", side_effect=OSError(self.anna.email)),
            mock.patch("inbox.emails._audit", side_effect=OperationalError("database unavailable")),
            self.assertLogs("inbox", level="WARNING") as logs,
        ):
            sent = send_document_email_task.apply(
                args=(str(document.pk),), retries=send_document_email_task.max_retries,
            ).get()

        self.assertFalse(sent)
        self.assertFalse(self.emailed_audit().exists())
        send, audit = formatted_events(logs)
        self.assertEqual(send["event"]["action"], "document-email-failed")
        self.assertEqual(send["error"], {"type": "OSError"})
        self.assertEqual(audit["event"]["action"], "document-email-audit-failed")
        self.assertEqual(audit["error"], {"type": "OperationalError"})
        for entry in (send, audit):
            self.assertEqual(entry["openzev"]["document_id"], str(document.pk))
        log = str((send, audit, logs.output))
        self.assertNotIn("database unavailable", log)
        self.assertNotIn(self.anna.email, log)
