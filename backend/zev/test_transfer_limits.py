"""ZIP-level hardening limits on the transfer archive import path.

``open_archive`` validates limits before returning the ``ZipFile``, so a
hostile archive is rejected before a single member is read. Member-count
and size caps are patched down to small values; the path-traversal and
compression-ratio checks run against their real limits with small
in-memory archives.
"""

import io
import zipfile
from datetime import datetime, timezone
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent, AuditEventStatus
from inbox.models import DeliveredDocument, DocumentKind
from inbox.services import store_file
from inbox.test_helpers import PDF, deliver_operator_document
from testing.helpers import authenticate, make_user
from testing.zips import ZIP_BOMB_BYTES, zip_upload
from zev.test_transfer import ZEV_URL, as_format_version, build_populated_zev, export_to_bytes
from zev.transfer import import_archive, inspect_archive, limits
from zev.transfer.export import credit_pdf_member_name, delivered_document_member_name, pdf_member_name
from zev.transfer.importer import open_archive
from zev.transfer.schema import ArchiveError


class TransferArchiveLimitTests(TestCase):
    def test_member_with_traversal_path_is_rejected(self):
        with self.assertRaisesRegex(ArchiveError, "unsafe path"):
            open_archive(zip_upload("archive.zip", {"../evil.txt": b"x"}))

    def test_member_with_backslash_traversal_path_is_rejected(self):
        # A Windows-style separator must not smuggle a ".." past the check.
        with self.assertRaisesRegex(ArchiveError, "unsafe path"):
            open_archive(zip_upload("archive.zip", {"..\\evil.txt": b"x"}))

    def test_member_with_drive_letter_path_is_rejected(self):
        # ``C:\evil`` is neither absolute nor a traversal, but is just as able
        # to escape a directory if a member is ever written to disk.
        with self.assertRaisesRegex(ArchiveError, "unsafe path"):
            open_archive(zip_upload("archive.zip", {"C:\\evil.txt": b"x"}))

    def test_member_with_absolute_path_is_rejected(self):
        with self.assertRaisesRegex(ArchiveError, "unsafe path"):
            open_archive(zip_upload("archive.zip", {"/etc/passwd": b"x"}))

    def test_archive_with_too_many_members_is_rejected(self):
        members = {f"readings/{i}.csv": b"meter_id,timestamp,energy_kwh\n" for i in range(6)}
        with mock.patch.object(limits, "MAX_TRANSFER_MEMBERS", 5):
            with self.assertRaisesRegex(ArchiveError, "too many members"):
                open_archive(zip_upload("archive.zip", members))

    def test_archive_over_decompressed_cap_is_rejected(self):
        with mock.patch.object(limits, "MAX_TRANSFER_DECOMPRESSED_BYTES", 100):
            with self.assertRaisesRegex(ArchiveError, "too large when decompressed"):
                open_archive(zip_upload("archive.zip", {"readings/0.csv": b"x" * 200}))

    def test_archive_over_compressed_cap_is_rejected(self):
        with mock.patch.object(limits, "MAX_TRANSFER_COMPRESSED_BYTES", 10):
            with self.assertRaisesRegex(ArchiveError, "too large"):
                open_archive(zip_upload("archive.zip", {"readings/0.csv": b"x" * 200}))

    def test_archive_with_a_high_ratio_member_is_rejected(self):
        with self.assertRaisesRegex(ArchiveError, "suspicious compression ratio"):
            open_archive(zip_upload("archive.zip", {"readings/bomb.csv": ZIP_BOMB_BYTES}))

    def test_archive_that_is_not_a_zip_is_rejected(self):
        with self.assertRaisesRegex(ArchiveError, "not a valid ZIP"):
            open_archive(SimpleUploadedFile("archive.zip", b"not a zip", content_type="application/zip"))

    def test_decompressed_cap_covers_the_documented_2m_row_scale(self):
        # One readings row is ~75 bytes of CSV and the transfer spec
        # contemplates archives at the 2M-row scale; an export that large
        # must round-trip instead of being refused at import.
        self.assertGreaterEqual(
            limits.MAX_TRANSFER_DECOMPRESSED_BYTES,
            2_000_000 * 75,
        )

    def test_only_document_members_share_the_separate_pdf_allowance(self):
        members = {
            "manifest.json": b"{}",
            delivered_document_member_name("ABCDEF01-1234-1234-1234-123456789ABC"): PDF,
            pdf_member_name("INV-1"): PDF,
            credit_pdf_member_name("INV-1"): PDF,
        }
        with mock.patch.object(limits, "MAX_TRANSFER_MEMBERS", 1):
            with open_archive(zip_upload("archive.zip", members)) as archive:
                self.assertEqual(len(archive.infolist()), 4)
            with self.assertRaisesRegex(ArchiveError, "too many members"):
                open_archive(zip_upload("archive.zip", {**members, "delivered_documents/other.pdf": PDF}))
        with mock.patch.object(limits, "MAX_TRANSFER_PDFS", 2):
            with self.assertRaisesRegex(ArchiveError, "too many PDF files"):
                open_archive(zip_upload("archive.zip", members))

    def test_other_document_ids_cannot_bypass_the_combined_pdf_limit(self):
        members = {
            delivered_document_member_name(f"abcdef01-1234-1234-1234-{i:012x}"): PDF
            for i in range(limits.MAX_TRANSFER_PDFS)
        }
        for document_id in ("ABCDEF02-1234-1234-1234-123456789ABC", "other"):
            with self.subTest(document_id=document_id), self.assertRaisesRegex(ArchiveError, "too many PDF files"):
                open_archive(zip_upload("archive.zip", {**members, delivered_document_member_name(document_id): PDF}))


class TransferExportLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = make_user("limits_manager", UserRole.USER)
        cls.admin = make_user("limits_admin", UserRole.ADMIN)
        cls.zev = build_populated_zev(cls.manager, meter_prefix="LIMIT")
        cls.participant = cls.zev.participants.get(party__first_name="Alice")

    def test_500_delivery_pdfs_plus_metadata_can_be_inspected_and_imported(self):
        stored = store_file(self.zev, PDF, "notice.pdf")
        DeliveredDocument.objects.bulk_create([
            DeliveredDocument(
                zev=self.zev, participant=self.participant, title=f"Notice {i}", kind=DocumentKind.OPERATOR,
                file=stored.name, file_name=stored.file_name, size_bytes=stored.size, sha256=stored.sha256,
            )
            for i in range(500)
        ])
        raw = export_to_bytes(self.zev, ["participants", "delivered_documents"])
        self.assertEqual(inspect_archive(io.BytesIO(raw))["counts"]["delivered_documents"], 500)
        # ZIP budgets also apply to an older export already on disk.
        self.assertEqual(inspect_archive(io.BytesIO(as_format_version(raw, 19)))["counts"]["delivered_documents"], 500)
        result = import_archive(io.BytesIO(raw), owner=self.admin)
        self.assertEqual(DeliveredDocument.objects.filter(zev_id=result["zev_id"], sha256=stored.sha256).count(), 500)

    def test_too_many_documents_refuses_download_before_opening_files_and_records_failure(self):
        deliver_operator_document(self.participant)
        client = APIClient()
        authenticate(client, self.manager)
        with mock.patch.object(limits, "MAX_TRANSFER_PDFS", 0), mock.patch.object(DeliveredDocument, "open_file") as opened:
            response = client.get(f"{ZEV_URL}/{self.zev.pk}/export/?sections=participants,delivered_documents")
        opened.assert_not_called()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "transfer_archive_limit")
        self.assertEqual(response.json()["params"], {"reason": "pdfs", "limit": 0})
        self.assertIn("too many PDF files", response.json()["detail"])
        self.assertTrue(AuditEvent.objects.filter(zev=self.zev, action_type="zev.export", status=AuditEventStatus.FAILED).exists())

    def test_expanded_limit_stops_a_meter_mid_stream_and_includes_prior_members(self):
        sections = ["participants", "metering_points"]
        with zipfile.ZipFile(io.BytesIO(export_to_bytes(self.zev, sections))) as metadata:
            prior = sum(info.file_size for info in metadata.infolist() if info.filename != "manifest.json")

        def readings(model, point):
            yield [point.meter_id, "x" * 1000]
            self.fail("Read past the first oversized CSV chunk.")

        with (
            mock.patch.object(limits, "MAX_TRANSFER_DECOMPRESSED_BYTES", prior + 500),
            mock.patch("zev.transfer.export.READING_CHUNK_SIZE", 2),  # header and one row
            mock.patch("zev.transfer.export._observation_rows", readings),
            self.assertRaisesRegex(ValueError, "decompressed"),
        ):
            export_to_bytes(self.zev, [*sections, "readings"])

    def test_exports_apply_metadata_and_decompressed_limits(self):
        with mock.patch.object(limits, "MAX_TRANSFER_MEMBERS", 1), self.assertRaisesRegex(ValueError, "too many members"):
            export_to_bytes(self.zev, ["zev"])
        with mock.patch.object(limits, "MAX_TRANSFER_DECOMPRESSED_BYTES", 100), self.assertRaisesRegex(ValueError, "decompressed"):
            export_to_bytes(self.zev, ["zev"])

    def test_upload_limit_includes_the_central_directory_and_multipart_reserve(self):
        with mock.patch("zev.transfer.export.datetime") as clock:
            clock.now.return_value = datetime(2026, 1, 1, tzinfo=timezone.utc)
            size = len(export_to_bytes(self.zev, ["zev"]))
            with mock.patch.object(limits, "MAX_TRANSFER_COMPRESSED_BYTES", size + 64 * 1024):
                self.assertEqual(len(export_to_bytes(self.zev, ["zev"])), size)
            with mock.patch.object(limits, "MAX_TRANSFER_COMPRESSED_BYTES", size + 64 * 1024 - 1):
                with self.assertRaisesRegex(ArchiveError, "too large"):
                    export_to_bytes(self.zev, ["zev"])

    def test_inspect_and_import_return_the_same_limit_diagnostic(self):
        client = APIClient()
        authenticate(client, self.admin)
        raw = export_to_bytes(self.zev, ["zev"])
        for action in ("inspect-archive", "import-archive"):
            with mock.patch.object(limits, "MAX_TRANSFER_MEMBERS", 1):
                response = client.post(f"{ZEV_URL}/{action}/", {
                    "file": SimpleUploadedFile("large.zip", raw, content_type="application/zip"),
                }, format="multipart")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["diagnostic"], {
                "code": "transfer_archive_limit", "params": {"reason": "members", "limit": 1},
            })

    def test_export_applies_the_same_per_member_compression_ratio_limit(self):
        document = deliver_operator_document(self.participant, body=PDF + ZIP_BOMB_BYTES)
        client = APIClient()
        authenticate(client, self.manager)
        response = client.get(f"{ZEV_URL}/{self.zev.pk}/export/?sections=participants,delivered_documents")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "transfer_archive_limit")
        self.assertEqual(response.json()["params"], {
            "reason": "compression_ratio", "limit": limits.MAX_TRANSFER_RATIO,
            "member": delivered_document_member_name(document.id), "section": "delivered_documents",
        })
