"""Operator documents: upload, audience, withdrawal (SPEC-2026-11-participant-document-inbox §5.2)."""

from datetime import date, timedelta
import hashlib
from io import BytesIO
from pathlib import Path
import signal
import socket
import subprocess
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
import pydyf
from pypdf.annotations import Link
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NullObject
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient
from weasyprint import HTML

from accounts.models import UserRole
from accounts.test_api_keys import create_api_key
from accounts.throttling import ApiKeyRateThrottle, InboxUploadThrottle
from audit.models import AuditEvent
from config.logging import Event
from inbox import pdf_check
from inbox.models import DeliveredDocument, DocumentKind
from inbox.test_helpers import PDF, blank_pdf, deliver_operator_document, pdf_bytes
from inbox.uploads import validated_upload
from invoices.test_helpers import make_participant, make_zev
from notifications.models import Notification
from testing.helpers import authenticate, make_user
from testing.openapi import validate_json_response
from zev.models import Participant, ZevAccessGrant, ZevAccessRole

DOCS = "/api/v1/inbox/documents/"


def upload(content=PDF, name="rules.pdf", content_type="application/pdf"):
    return SimpleUploadedFile(name, content, content_type=content_type)


class UploadTests(TestCase):
    def setUp(self):
        self.owner = make_user("inbox_up_owner", UserRole.USER)
        self.zev = make_zev(self.owner)
        self.account = make_user("inbox_up_account", UserRole.USER)
        self.anna = make_participant(self.zev, user=self.account, first="Anna", last="A")
        self.ben = make_participant(self.zev, first="Ben", last="B")
        self.client = APIClient()
        authenticate(self.client, self.owner)

    def post(self, *, user=None, **fields):
        client = self.client
        if user is not None:
            client = APIClient()
            authenticate(client, user)
        body = {"zev": str(self.zev.pk), "title": "House rules", "file": upload(), **fields}
        return client.post(DOCS, body, format="multipart")

    def test_upload_all_creates_a_row_per_current_participant(self):
        Participant.objects.create(
            zev=self.zev, first_name="Old", last_name="Gone", email="old@example.com",
            valid_from=date(2020, 1, 1), valid_to=timezone.localdate() - timedelta(days=30),
        )

        response = self.post()

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["delivered"], 2)
        rows = DeliveredDocument.objects.filter(kind=DocumentKind.OPERATOR)
        self.assertEqual({row.participant_id for row in rows}, {self.anna.pk, self.ben.pk})
        # One stored file backs every row, and the batch ties them together.
        self.assertEqual(len({row.file.name for row in rows}), 1)
        self.assertEqual({str(row.batch_id) for row in rows}, {body["batch_id"]})
        self.assertEqual({row.delivered_by_id for row in rows}, {self.owner.pk})
        self.assertEqual(rows[0].title, "House rules")

    def test_a_person_with_two_participant_rows_gets_one_copy(self):
        # Ben's flat and his parking space: one account, one inbox.
        flat = make_participant(self.zev, user=self.account, first="Anna", last="A2")
        response = self.post()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["delivered"], 2)
        rows = DeliveredDocument.objects.filter(kind=DocumentKind.OPERATOR)
        self.assertEqual(rows.filter(participant__user=self.account).count(), 1)
        self.assertFalse(rows.filter(participant=flat).exists())

    def test_selecting_both_rows_of_one_person_still_gives_one_copy(self):
        second = make_participant(self.zev, user=self.account, first="Anna", last="A2")

        response = self.post(audience="selected", participant_ids=[str(self.anna.pk), str(second.pk)])

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["delivered"], 1)

    def test_rows_without_an_account_are_not_merged(self):
        make_participant(self.zev, first="Ben", last="B2")

        self.assertEqual(self.post().json()["delivered"], 3)

    def test_upload_selected_delivers_only_to_the_chosen(self):
        make_participant(self.zev, first="Unselected", last="C")
        selected = [self.anna.pk, self.ben.pk]
        # The multipart encoder repeats participant_ids, as the browser does with FormData.append.
        response = self.post(audience="selected", participant_ids=[str(pk) for pk in selected])

        self.assertEqual(response.status_code, 201, response.content)
        validate_json_response(response)
        self.assertEqual(response.json()["delivered"], 2)
        self.assertCountEqual(DeliveredDocument.objects.values_list("participant_id", flat=True), selected)

    def test_upload_selected_rejects_participant_of_other_zev(self):
        other_zev = make_zev(self.owner, "Other")
        stranger = make_participant(other_zev, first="Eve", last="E")

        response = self.post(audience="selected", participant_ids=[str(stranger.pk)])

        self.assertEqual(response.status_code, 400)
        self.assertIn("participant_ids", response.json())
        self.assertFalse(DeliveredDocument.objects.exists())

    def test_selected_without_participants_is_a_field_error(self):
        response = self.post(audience="selected")

        self.assertEqual(response.status_code, 400)
        self.assertIn("participant_ids", response.json())
        validate_json_response(response)
        for fields, key in (({"participant_ids": ["bad"]}, "participant_ids"), ({"audience": "unknown"}, "audience")):
            with self.subTest(field=key):
                response = self.post(**fields)
                self.assertEqual(response.status_code, 400)
                self.assertIn(key, response.json())
                validate_json_response(response)

    def assert_rejected(self, file, code="inbox_pdf_invalid", status=400):
        with self.captureOnCommitCallbacks(execute=True), mock.patch("inbox.views.store_file") as store:
            response = self.post(file=file, notify="true")
        self.assertEqual(response.status_code, status, response.content)
        validate_json_response(response)
        self.assertEqual(response.json()["code"], code)
        if status == 400:
            self.assertEqual(response.json()["file"], [response.json()["detail"]])
        self.assertNotIn("rules.pdf", response.json()["detail"])
        store.assert_not_called()
        self.assertFalse(DeliveredDocument.objects.exists())
        self.assertFalse(AuditEvent.objects.filter(action_type="inbox.document.delivered").exists())
        self.assertFalse(Notification.objects.filter(type="document.delivered").exists())
        self.assertEqual(mail.outbox, [])

    def test_requires_pdf_extension_even_with_pdf_content_and_mime(self):
        with mock.patch("inbox.uploads.subprocess.run") as parser:
            for name in ("rules", "rules.pdf.txt", "rules.htm", ".pdf"):
                with self.subTest(name=name):
                    self.assert_rejected(upload(name=name))
            parser.assert_not_called()

    def test_rejects_invalid_structure_and_unsupported_version(self):
        for body in (
            b"Notice", b"%PDF-1.7\n%%EOF", PDF[:-10], PDF + b"extra", PDF.replace(b"%PDF-1.", b"%PDF-9."),
            pdf_bytes(blank_pdf(0)),
        ):
            with self.subTest(length=len(body)):
                self.assert_rejected(upload(body))

    def test_page_limit(self):
        self.assert_rejected(upload(pdf_bytes(blank_pdf(501))), "inbox_pdf_limits")
        self.assertEqual(self.post(file=upload(pdf_bytes(blank_pdf(500)))).status_code, 201)

    def test_small_object_and_graph_budgets_stop_a_normal_document(self):
        # The compressed document has an xref stream. pypdf wraps its limit
        # in a read error, unlike the direct limit on a classic xref table.
        compressed = HTML(string="<p>Notice</p>").write_pdf()
        for limit, body in (("MAX_OBJECTS", PDF), ("MAX_OBJECTS", compressed), ("MAX_VALUES", PDF)):
            with self.subTest(limit=limit, size=len(body)), mock.patch.object(pdf_check, limit, 2):
                self.assertEqual(pdf_check._exit_code(body), pdf_check.TOO_COMPLEX)

    def test_accepts_a_linearized_pdf(self):
        # Generated once from blank_pdf(2) with qpdf --deterministic-id --linearize.
        body = Path(__file__).with_name("fixtures").joinpath("linearized.pdf").read_bytes()
        self.assertEqual(self.post(file=upload(body)).status_code, 201)

    def test_accepts_a_static_document_at_the_default_size_limit(self):
        # Use compressed page dictionaries and xref, with a large content
        # stream. The checker must resolve the former without rendering the latter.
        pdf = pydyf.PDF()
        stream = pydyf.Stream([b" " * (10 * 1024**2 - 1000)])
        pdf.add_object(stream)
        pdf.add_page(pydyf.Dictionary({
            "Type": "/Page", "Parent": pdf.pages.reference, "MediaBox": pydyf.Array([0, 0, 595, 842]),
            "Resources": pydyf.Dictionary(), "Contents": stream.reference,
        }))
        output = BytesIO()
        pdf.write(output, compress=True)
        body = output.getvalue()
        self.assertIn(b"/ObjStm", body)
        body += b"\n" * (10 * 1024**2 - len(body))
        self.assertEqual(len(body), 10 * 1024**2)
        self.assertEqual(self.post(file=upload(body)).status_code, 201)

    def test_link_policy(self):
        relative = blank_pdf()
        relative.add_annotation(0, Link(rect=(0, 0, 50, 10), url="terms.pdf"))
        self.assert_rejected(upload(pdf_bytes(relative)), "inbox_pdf_unsupported")
        writer = blank_pdf()
        writer.add_annotation(0, Link(rect=(0, 0, 50, 10), url="mailto:info@example.org"))
        self.assertEqual(self.post(file=upload(pdf_bytes(writer))).status_code, 201)

    def test_rejects_encryption_even_with_an_empty_user_password(self):
        for password in ("", "sample"):
            writer = blank_pdf()
            writer.encrypt(password, owner_password="owner", algorithm="AES-128")
            self.assert_rejected(upload(pdf_bytes(writer)), "inbox_pdf_unsupported")

    def test_rejects_forms_attachments_and_event_actions(self):
        form = blank_pdf()
        form.root_object[NameObject("/AcroForm")] = DictionaryObject({
            NameObject("/Fields"): ArrayObject([DictionaryObject({NameObject("/FT"): NameObject("/Sig")})]),
        })
        attached = blank_pdf()
        attached.add_attachment("note.txt", b"note")
        events = blank_pdf(2)
        events.pages[1][NameObject("/AA")] = DictionaryObject()
        action = blank_pdf()
        action.root_object[NameObject("/OpenAction")] = DictionaryObject({NameObject("/S"): NameObject("/JavaScript")})
        for writer in (form, attached, events, action):
            self.assert_rejected(upload(pdf_bytes(writer)), "inbox_pdf_unsupported")

    def test_empty_form_and_null_page_contents_are_static(self):
        writer = blank_pdf()
        form = DictionaryObject({NameObject("/Fields"): ArrayObject()})
        writer.root_object[NameObject("/AcroForm")] = form
        writer.pages[0][NameObject("/Contents")] = NullObject()
        self.assertEqual(self.post(file=upload(pdf_bytes(writer))).status_code, 201)
        form[NameObject("/XFA")] = ArrayObject()
        self.assertEqual(pdf_check._exit_code(pdf_bytes(writer)), pdf_check.UNSUPPORTED)
        form.clear()
        self.assertEqual(pdf_check._exit_code(pdf_bytes(writer)), pdf_check.UNSUPPORTED)

    def test_map_values_are_checked_even_when_resource_names_look_like_actions(self):
        writer = blank_pdf()
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font")})
        fonts = DictionaryObject({NameObject("/AA"): font})
        writer.pages[0]["/Resources"][NameObject("/Font")] = writer._add_object(fonts)
        font[NameObject("/AA")] = DictionaryObject()
        self.assert_rejected(upload(pdf_bytes(writer)), "inbox_pdf_unsupported")
        del font["/AA"]
        # The same reference in an ordinary dictionary must still be checked.
        writer.root_object[NameObject("/Extra")] = fonts.indirect_reference
        self.assert_rejected(upload(pdf_bytes(writer)), "inbox_pdf_unsupported")

    def test_checker_distinguishes_wrapped_limits_from_programming_errors(self):
        def wrapped_limit(*args, **kwargs):
            try:
                raise MemoryError
            except MemoryError:
                raise ValueError("wrapped")

        with mock.patch.object(pdf_check, "PdfReader", side_effect=wrapped_limit):
            self.assertEqual(pdf_check._exit_code(PDF), pdf_check.TOO_COMPLEX)
        with mock.patch.object(pdf_check, "PdfReader", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                pdf_check._exit_code(PDF)

    def test_destination_names_are_not_actions(self):
        writer = blank_pdf()
        destination = ArrayObject([writer.pages[0].indirect_reference, NameObject("/Fit")])
        names = DictionaryObject({NameObject("/S"): destination, NameObject("/AA"): DictionaryObject()})
        writer.root_object[NameObject("/Dests")] = names
        writer.root_object[NameObject("/OpenAction")] = destination
        self.assert_rejected(upload(pdf_bytes(writer)))
        names[NameObject("/AA")] = DictionaryObject({NameObject("/D"): destination})
        self.assertEqual(self.post(file=upload(pdf_bytes(writer))).status_code, 201)

    def test_accepts_a_type_three_font_with_a_glyph_called_s(self):
        writer = blank_pdf()
        font = DictionaryObject.read_from_stream(BytesIO(
            b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 500 500] /FontMatrix [.001 0 0 .001 0 0] "
            b"/Encoding << /Type /Encoding /Differences [83 /S /AA] >> /FirstChar 83 /LastChar 84 /Widths [500 500] >>"
        ), None)
        glyph = DecodedStreamObject()
        glyph.set_data(b"500 0 d0\n")
        reference = writer._add_object(glyph)
        font[NameObject("/CharProcs")] = DictionaryObject({NameObject("/S"): reference, NameObject("/AA"): reference})
        writer.pages[0]["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/JS"): font})
        self.assertEqual(self.post(file=upload(pdf_bytes(writer))).status_code, 201)

    @override_settings(FILE_UPLOAD_MAX_MEMORY_SIZE=1)
    def test_accepts_a_compressed_multi_page_print_with_links_and_preserves_bytes(self):
        body = HTML(string=(
            '<h1>House rules</h1><a href="https://example.org/">Contact</a>'
            '<p style="break-before: page">The terms /JavaScript and /Launch are text.</p>'
        )).write_pdf()
        with override_settings(INBOX_MAX_UPLOAD_BYTES=len(body)):
            response = self.post(file=upload(body, "Notice.PDF", "application/octet-stream"))
        self.assertEqual(response.status_code, 201, response.content)
        row = DeliveredDocument.objects.get(participant=self.anna)
        self.assertEqual(row.sha256, hashlib.sha256(body).hexdigest())
        with row.open_file() as stored:
            self.assertEqual(stored.read(), body)

    @override_settings(INBOX_MAX_UPLOAD_BYTES=64)
    def test_actual_read_is_bounded_even_if_size_is_wrong(self):
        file = upload()
        file.size = 64
        with self.assertRaises(ValidationError):
            validated_upload(file, zev_id=self.zev.pk)
        self.assertEqual(file.tell(), 65)

    @override_settings(INBOX_MAX_UPLOAD_BYTES=64)
    def test_upload_rejects_oversize(self):
        self.assert_rejected(upload(), "inbox_pdf_too_large")

    def test_upload_rejects_empty(self):
        self.assert_rejected(upload(b""))

    def test_checker_failures_block_storage(self):
        with self.assertLogs("inbox.uploads", level="ERROR") as logs, mock.patch(
            "inbox.uploads.subprocess.run", side_effect=subprocess.TimeoutExpired("pdf", 6),
        ):
            self.assert_rejected(upload(), "inbox_check_unavailable", 503)
        self.assertEqual(logs.records[0].error_code, "pdf_checker_timeout")
        self.assertEqual(logs.records[0].exception_class, subprocess.TimeoutExpired)
        with mock.patch("inbox.uploads.subprocess.run", side_effect=OSError("unavailable")):
            self.assert_rejected(upload(), "inbox_check_unavailable", 503)
        with mock.patch("inbox.uploads.subprocess.run") as run:
            run.return_value.returncode = -signal.SIGXCPU
            self.assert_rejected(upload(), "inbox_pdf_limits")
            self.assertEqual(run.call_args.kwargs["input"], PDF)
            self.assertEqual(run.call_args.kwargs["env"], {})
            self.assertEqual(run.call_args.kwargs["stderr"], subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs["timeout"], 6)
            run.return_value.returncode = -signal.SIGKILL
            self.assert_rejected(upload(), "inbox_check_unavailable", 503)
            run.return_value.returncode = 1
            self.assert_rejected(upload(), "inbox_check_unavailable", 503)

    @override_settings(INBOX_CLAMD_SOCKET="/run/clamd.sock")
    def test_optional_scanner_only_accepts_a_clean_local_scan(self):
        with mock.patch("inbox.uploads.socket.socket") as connect:
            scanner = connect.return_value.__enter__.return_value
            scanner.recv.side_effect = [b"stream: O", b"K\0", b""]
            response = self.post()
        self.assertEqual(response.status_code, 201, response.content)
        connect.assert_called_once_with(socket.AF_UNIX, socket.SOCK_STREAM)
        scanner.connect.assert_called_once_with("/run/clamd.sock")
        sent = b"".join(call.args[0] for call in scanner.sendall.call_args_list)
        self.assertEqual(sent, b"zINSTREAM\0" + len(PDF).to_bytes(4, "big") + PDF + bytes(4))

    @override_settings(INBOX_CLAMD_SOCKET="/run/clamd.sock")
    def test_scanner_rejections_and_failures_are_private_and_fail_closed(self):
        with self.assertLogs("inbox.uploads", level="WARNING") as logs, mock.patch("inbox.uploads.socket.socket") as connect:
            scanner = connect.return_value.__enter__.return_value
            scanner.recv.side_effect = [b"stream: rules.pdf FOUND\0", b""]
            self.assert_rejected(upload(), "inbox_pdf_blocked")
            for reply in ([b"stream: OK", b""], [b"stream: rules.pdf ERROR\0", b""], TimeoutError()):
                scanner.recv.side_effect = reply
                self.assert_rejected(upload(), "inbox_check_unavailable", 503)
            scanner.connect.side_effect = PermissionError("rules.pdf")
            self.assert_rejected(upload(), "inbox_check_unavailable", 503)
        blocked, *failed = logs.records
        self.assertEqual(blocked.msg, Event.INBOX_SCAN_BLOCKED)
        self.assertEqual([record.error_code for record in failed], [
            "pdf_scan_reply", "pdf_scan_reply", "pdf_scan_timeout", "pdf_scan_failed",
        ])
        self.assertEqual(failed[-1].exception_class, PermissionError)
        for record in logs.records:
            self.assertEqual(record.zev_id, self.zev.pk)
            self.assertIsNone(record.exc_info)
            self.assertNotIn("rules.pdf", str(vars(record)))

    def test_upload_ignores_client_content_type(self):
        response = self.post(file=upload(PDF, "../../notice.PdF", content_type="text/html"))

        self.assertEqual(response.status_code, 201)
        row = DeliveredDocument.objects.first()
        self.assertEqual(row.content_type, "application/pdf")
        self.assertNotIn("..", row.file_name)
        self.assertNotIn("/", row.file_name)
        self.assertTrue(row.file.name.startswith(f"inbox/documents/{self.zev.pk}/"))
        self.assertNotIn("notice", row.file.name)

    def test_zev_disabled_during_check_prevents_storage(self):
        def disable(_file, *, zev_id):
            type(self.zev).objects.filter(pk=self.zev.pk).update(disabled_at=timezone.now())
            return PDF

        with mock.patch("inbox.views.validated_upload", side_effect=disable), mock.patch("inbox.views.store_file") as store:
            self.assertEqual(self.post().status_code, 400)
        store.assert_not_called()

    def test_manager_grant_revoked_during_check_prevents_storage(self):
        manager = make_user("inbox_grant", UserRole.USER)
        grant = ZevAccessGrant.objects.create(zev=self.zev, user=manager, role=ZevAccessRole.MANAGER)

        def revoke(_file, *, zev_id):
            ZevAccessGrant.objects.filter(pk=grant.pk).update(role=ZevAccessRole.VIEWER)
            return PDF

        with mock.patch("inbox.views.validated_upload", side_effect=revoke) as check, mock.patch("inbox.views.store_file") as store:
            self.assertEqual(self.post(user=manager).status_code, 404)
        check.assert_called_once()
        store.assert_not_called()
        self.assertFalse(DeliveredDocument.objects.exists())

    @mock.patch.object(InboxUploadThrottle, "THROTTLE_RATES", {"inbox_upload": "1/minute"})
    def test_upload_budget_is_shared_by_key_and_browser_and_does_not_affect_reads(self):
        cache.clear()
        self.addCleanup(cache.clear)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Api-Key {create_api_key(self.owner)[1]}")
        self.assertEqual(client.post(DOCS, {}, format="multipart").status_code, 400)
        with mock.patch("inbox.views.validated_upload") as check:
            response = self.post()
        self.assertEqual(response.status_code, 429)
        validate_json_response(response)
        self.assertEqual(response.json()["code"], "throttled")
        self.assertGreater(response.json()["params"]["wait_seconds"], 0)
        check.assert_not_called()
        self.assertEqual(self.client.get(DOCS).status_code, 200)

    @mock.patch.object(ApiKeyRateThrottle, "THROTTLE_RATES", {"api_key": "1/minute"})
    def test_upload_still_uses_the_api_key_budget(self):
        cache.clear()
        self.addCleanup(cache.clear)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Api-Key {create_api_key(self.owner)[1]}")
        self.assertEqual(client.get(DOCS).status_code, 200)
        self.assertEqual(client.post(DOCS, {}, format="multipart").status_code, 429)

    def test_upload_refused_for_disabled_zev(self):
        self.zev.disabled_at = timezone.now()
        self.zev.save(update_fields=["disabled_at"])

        self.assertEqual(self.post().status_code, 400)
        self.assertEqual(self.post(user=make_user("inbox_up_admin", UserRole.ADMIN)).status_code, 201)

    def test_later_participant_gets_no_backlog(self):
        self.post()
        late = make_participant(self.zev, first="Late", last="Comer")

        self.assertFalse(DeliveredDocument.objects.filter(participant=late).exists())

    def test_response_counts_recipients_without_account(self):
        body = self.post().json()

        self.assertEqual((body["delivered"], body["without_account"]), (2, 1))
        self.assertEqual(len(body["documents"]), 2)

    def test_the_participant_downloads_exactly_what_was_uploaded(self):
        self.post()
        document = DeliveredDocument.objects.get(participant=self.anna)
        client = APIClient()
        authenticate(client, self.account)

        response = client.get(f"{DOCS}{document.pk}/file/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), PDF)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertIn("attachment", response["Content-Disposition"])

    def test_only_a_manager_of_the_zev_may_upload(self):
        stranger = make_user("inbox_up_stranger", UserRole.USER)
        make_zev(stranger, "Elsewhere")

        with mock.patch("inbox.views.validated_upload") as check:
            self.assertEqual(self.post(user=stranger).status_code, 404)
            self.assertEqual(self.post(user=self.account).status_code, 404)
            check.assert_not_called()
        self.assertFalse(DeliveredDocument.objects.exists())

    def test_anonymous_is_refused(self):
        response = APIClient().post(DOCS, {"zev": str(self.zev.pk), "title": "x", "file": upload()}, format="multipart")

        self.assertEqual(response.status_code, 401)

    def test_a_failed_batch_leaves_no_file_and_no_rows(self):
        before = set(default_storage.listdir(f"inbox/documents/{self.zev.pk}")[1]) if default_storage.exists(f"inbox/documents/{self.zev.pk}") else set()
        with mock.patch("inbox.views.deliver", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.post()

        self.assertFalse(DeliveredDocument.objects.exists())
        after = set(default_storage.listdir(f"inbox/documents/{self.zev.pk}")[1]) if default_storage.exists(f"inbox/documents/{self.zev.pk}") else set()
        self.assertEqual(after, before)

    def test_audit_event_per_recipient(self):
        self.post()

        self.assertEqual(AuditEvent.objects.filter(action_type="inbox.document.delivered").count(), 2)


class WithdrawTests(TestCase):
    def setUp(self):
        self.owner = make_user("inbox_wd_owner", UserRole.USER)
        self.zev = make_zev(self.owner)
        self.account = make_user("inbox_wd_account", UserRole.USER)
        self.participant = make_participant(self.zev, user=self.account)
        self.document = deliver_operator_document(self.participant)
        self.client = APIClient()
        authenticate(self.client, self.owner)

    def url(self, document=None):
        return f"{DOCS}{(document or self.document).pk}/withdraw/"

    def test_manager_withdraws_an_operator_document_and_keeps_the_file(self):
        response = self.client.post(self.url())

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.json()["withdrawn_at"])
        self.document.refresh_from_db()
        self.assertEqual(self.document.withdrawn_by, self.owner)
        self.assertTrue(default_storage.exists(self.document.file.name))

    def test_a_withdrawn_document_disappears_for_the_participant_only(self):
        self.client.post(self.url())
        participant = APIClient()
        authenticate(participant, self.account)

        self.assertEqual(participant.get(f"{DOCS}{self.document.pk}/").status_code, 404)
        self.assertEqual(participant.get(f"{DOCS}{self.document.pk}/file/").status_code, 404)
        listed = self.client.get(DOCS, {"include_withdrawn": "true"}).json()["results"]
        self.assertEqual([row["id"] for row in listed], [str(self.document.pk)])

    def test_withdrawing_twice_is_harmless(self):
        first = self.client.post(self.url()).json()["withdrawn_at"]
        second = self.client.post(self.url())

        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["withdrawn_at"], first)

    def test_a_document_that_is_not_an_operator_document_cannot_be_withdrawn(self):
        report = DeliveredDocument.objects.create(
            zev=self.zev, participant=self.participant, kind=DocumentKind.TARIFF_OVERVIEW, title="T",
            file=default_storage.save("inbox/documents/x.pdf", ContentFile(PDF)), sha256="a" * 64,
        )

        response = self.client.post(self.url(report))

        self.assertEqual(response.status_code, 400)
        report.refresh_from_db()
        self.assertIsNone(report.withdrawn_at)

    def test_participant_viewer_and_stranger_cannot_withdraw(self):
        viewer = make_user("inbox_wd_viewer", UserRole.USER)
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
        stranger = make_user("inbox_wd_stranger", UserRole.USER)
        make_zev(stranger, "Elsewhere")
        for user in (self.account, viewer, stranger):
            client = APIClient()
            authenticate(client, user)
            self.assertEqual(client.post(self.url()).status_code, 404, user.username)

        self.document.refresh_from_db()
        self.assertIsNone(self.document.withdrawn_at)

    def test_withdrawal_is_audited(self):
        self.client.post(self.url())

        self.assertTrue(AuditEvent.objects.filter(action_type="inbox.document.withdrawn").exists())
