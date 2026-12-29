"""The ``invoice_pdfs`` transfer-archive section (format version 3).

Opt-in and dependent on ``invoices`` (an invoice's PDF means nothing without
the invoice it belongs to). The member name is a deterministic function of
``invoice_number`` (``pdf_member_name`` in ``export.py``, mirroring
``_reading_csv_name``'s reasoning) rather than something read from the
manifest, so the round-trip tests here also stand in as tests of that
function agreeing with itself on both sides.
"""
import io
import json
import zipfile
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models.query import QuerySet
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent, AuditEventStatus
from inbox.models import DocumentKind
from inbox.services import deliver
from inbox.test_helpers import PDF
from invoices.models import Credit, Invoice, InvoicePdfStatus, InvoiceStatus
from invoices.pdf_origin import is_local_render
from invoices.workflow import cancel_invoice
from testing.helpers import authenticate as auth, make_user, create_managed_zev
from zev.transfer import ImportFailed, import_archive
from zev.models import Zev
from zev.transfer.export import credit_pdf_member_name, delivered_document_member_name, pdf_member_name
from zev.transfer.schema import FORMAT_VERSION, SECTIONS, SUPPORTED_FORMAT_VERSIONS

from .test_transfer import as_format_version, build_populated_zev, export_and_clear, export_to_bytes, rewrite_archive

ZEV_URL = "/api/v1/zev/zevs"


def _attach_pdf(invoice, content=b"%PDF-1.4 fake invoice"):
    invoice.pdf_file.save(f"invoice_{invoice.invoice_number}.pdf", ContentFile(content), save=False)
    Invoice.objects.filter(pk=invoice.pk).update(
        pdf_file=invoice.pdf_file.name, pdf_status=InvoicePdfStatus.READY,
    )
    invoice.refresh_from_db()
    return invoice


class FormatVersionTests(TestCase):
    def test_format_version_is_22(self):
        self.assertEqual(FORMAT_VERSION, 22)

    def test_versions_1_through_22_are_supported(self):
        self.assertEqual(SUPPORTED_FORMAT_VERSIONS, frozenset(range(1, 23)))

    def test_invoice_pdfs_is_a_known_section_depending_on_invoices(self):
        from zev.transfer.schema import SECTION_DEPENDENCIES, SECTION_INVOICE_PDFS, SECTION_INVOICES

        self.assertIn(SECTION_INVOICE_PDFS, SECTIONS)
        self.assertEqual(SECTION_DEPENDENCIES[SECTION_INVOICE_PDFS], (SECTION_INVOICES,))


class MemberNamingTests(TestCase):
    def test_deterministic_and_collision_safe(self):
        """Same construction, same reason, as the reading-CSV member name:
        distinct numbers that sanitise to the same string must not collide."""
        self.assertEqual(pdf_member_name("INV-00001"), pdf_member_name("INV-00001"))
        self.assertNotEqual(pdf_member_name("INV/00001"), pdf_member_name("INV_00001"))

    def test_stays_under_the_invoices_pdf_directory(self):
        self.assertTrue(pdf_member_name("INV-00001").startswith("invoices/pdf/"))
        self.assertTrue(pdf_member_name("INV-00001").endswith(".pdf"))


class RoundTripTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("pdf_owner", UserRole.USER)
        cls.importer = make_user("pdf_importer", UserRole.ADMIN)

    def _zev_with_pdf_invoice(self, *, meter_prefix):
        zev = build_populated_zev(self.owner, name="PDF ZEV", meter_prefix=meter_prefix)
        invoice = Invoice.objects.get(zev=zev)
        _attach_pdf(invoice, content=b"%PDF-1.4 the real bytes")
        return zev, invoice

    def test_pdf_travels_when_the_section_is_selected(self):
        zev, invoice = self._zev_with_pdf_invoice(meter_prefix="RTP")
        raw = export_and_clear(zev, ["zev", "participants", "invoices", "invoice_pdfs"])

        result = import_archive(io.BytesIO(raw), owner=self.importer)
        imported = Invoice.objects.get(zev_id=result["zev_id"], invoice_number=invoice.invoice_number)

        self.assertTrue(imported.pdf_file.name)
        self.assertFalse(is_local_render(imported.pk, imported.pdf_file.name, b"%PDF-1.4 the real bytes"))
        self.assertEqual(imported.pdf_status, InvoicePdfStatus.READY)
        with imported.pdf_file.open("rb") as f:
            self.assertEqual(f.read(), b"%PDF-1.4 the real bytes")
        self.assertEqual(result["counts"]["invoice_pdfs"], 1)

    def test_pdf_does_not_travel_when_the_section_is_not_selected(self):
        zev, invoice = self._zev_with_pdf_invoice(meter_prefix="RTN")
        raw = export_and_clear(zev, ["zev", "participants", "invoices"])

        result = import_archive(io.BytesIO(raw), owner=self.importer)
        imported = Invoice.objects.get(zev_id=result["zev_id"], invoice_number=invoice.invoice_number)

        self.assertFalse(imported.pdf_file)
        self.assertEqual(imported.pdf_status, InvoicePdfStatus.NONE)
        self.assertNotIn("invoice_pdfs", result["counts"])

    def test_cancelling_a_transferred_replacement_keeps_its_pdf_and_links(self):
        zev, original = self._zev_with_pdf_invoice(meter_prefix="RTO")
        original.payments.all().delete()
        original.credits.all().delete()
        cancel_invoice(original)
        replacement = Invoice.objects.create(
            zev=zev, participant=original.participant, invoice_number="AAA-00003",
            period_start=original.period_start, period_end=original.period_end, status=InvoiceStatus.APPROVED,
            approved_at=original.approved_at + timedelta(days=1),
        )
        _attach_pdf(replacement, content=b"%PDF-1.4 replacement")
        raw = export_and_clear(zev, ["zev", "participants", "invoices", "invoice_pdfs"])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            invoices = json.loads(archive.read("invoices.json"))
        self.assertEqual([row["invoice_number"] for row in invoices], [original.invoice_number, replacement.invoice_number])

        # Older exports sorted by number, reversing this prefix change.
        legacy = rewrite_archive(raw, replace={"invoices.json": invoices[::-1]})
        result = import_archive(io.BytesIO(legacy), owner=self.importer)
        imported = Invoice.objects.filter(zev_id=result["zev_id"])
        original = imported.get(invoice_number=original.invoice_number)
        replacement = imported.get(invoice_number=replacement.invoice_number)
        cancel_invoice(replacement)

        client = APIClient()
        auth(client, self.importer)
        url = "/api/v1/invoices/invoices/"
        period = {"zev_id": str(original.zev_id), "period_start": "2026-01-01", "period_end": "2026-01-31"}
        self.assertEqual(client.get(f"{url}{original.pk}/").data["replaced_by"]["id"], str(replacement.pk))
        detail = client.get(f"{url}{replacement.pk}/").data
        self.assertIsNone(detail["replaced_by"])
        self.assertEqual([row["id"] for row in detail["replaces"]], [str(original.pk)])
        rows = client.get(f"{url}period-overview/", period).data["rows"]
        self.assertEqual([row["invoice"]["id"] for row in rows if row["invoice"]], [str(replacement.pk)])
        response = client.post(f"{url}download-pdfs/", period, format="json")
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertEqual(archive.namelist(), ["AAA-00003.pdf"])
            self.assertEqual(archive.read("AAA-00003.pdf"), b"%PDF-1.4 replacement")

    def test_replacement_order_survives_a_change_of_invoice_prefix(self):
        zev, original = self._zev_with_pdf_invoice(meter_prefix="RTO")
        # The shared fixture is partially paid. Use an unpaid original that
        # can be cancelled and replaced without a credit-note reversal.
        original.payments.all().delete()
        original.credits.all().delete()
        original.status = InvoiceStatus.CANCELLED
        original.save(update_fields=["status"])
        replacement = Invoice.objects.create(
            zev=zev, participant=original.participant, invoice_number="AAA-00003",
            period_start=original.period_start, period_end=original.period_end, status=InvoiceStatus.APPROVED,
        )
        _attach_pdf(replacement, content=b"%PDF-1.4 replacement")
        raw = export_and_clear(zev, ["zev", "participants", "invoices", "invoice_pdfs"])
        result = import_archive(io.BytesIO(raw), owner=self.importer)
        rows = list(Invoice.objects.filter(zev_id=result["zev_id"]).order_by("created_at", "id"))
        self.assertEqual([row.invoice_number for row in rows], [
            original.invoice_number, replacement.invoice_number,
        ])
        self.assertEqual(result["counts"]["invoice_pdfs"], 2)
        for row, expected in zip(rows, (b"%PDF-1.4 the real bytes", b"%PDF-1.4 replacement"), strict=True):
            with row.pdf_file.open("rb") as handle:
                self.assertEqual(handle.read(), expected)

    def test_an_invoice_with_no_pdf_contributes_no_member_and_is_unaffected(self):
        zev = build_populated_zev(self.owner, name="No-PDF ZEV", meter_prefix="NOP")
        invoice = Invoice.objects.get(zev=zev)
        self.assertFalse(invoice.pdf_file)
        raw = export_and_clear(zev, ["zev", "participants", "invoices", "invoice_pdfs"])

        result = import_archive(io.BytesIO(raw), owner=self.importer)
        imported = Invoice.objects.get(zev_id=result["zev_id"], invoice_number=invoice.invoice_number)

        self.assertFalse(imported.pdf_file)
        self.assertEqual(result["counts"]["invoice_pdfs"], 0)

    def test_selecting_invoice_pdfs_without_invoices_is_refused(self):
        zev, _invoice = self._zev_with_pdf_invoice(meter_prefix="DEP")
        with self.assertRaises(ValueError) as ctx:
            export_to_bytes(zev, ["zev", "invoice_pdfs"])
        self.assertIn("invoice_pdfs requires invoices", str(ctx.exception))

    def test_v1_and_v2_archives_without_the_section_still_import(self):
        """Backward compatibility: an archive written before this section
        existed has no invoices/pdf/ members and must still import cleanly."""
        zev = build_populated_zev(self.owner, name="Legacy ZEV", meter_prefix="LEG")
        raw = export_and_clear(zev, ["zev", "participants", "invoices"])
        raw = as_format_version(raw, 2)

        result = import_archive(io.BytesIO(raw), owner=self.importer)
        self.assertEqual(result["counts"]["invoices"], 1)


class ManifestVerificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("pdf_verify_owner", UserRole.USER)
        cls.importer = make_user("pdf_verify_importer", UserRole.ADMIN)

    def test_a_dropped_pdf_member_is_reported_not_silently_missing(self):
        """The manifest still declares one invoice_pdfs count, but the member
        that would satisfy it is gone — _verify_manifest_counts must catch
        the shortfall rather than the import quietly producing zero."""
        zev = build_populated_zev(self.owner, name="Verify ZEV", meter_prefix="VER")
        invoice = Invoice.objects.get(zev=zev)
        _attach_pdf(invoice)
        raw = export_and_clear(zev, ["zev", "participants", "invoices", "invoice_pdfs"])
        member = pdf_member_name(invoice.invoice_number)
        tampered = rewrite_archive(raw, drop=(member,))

        with self.assertRaises(ImportFailed) as ctx:
            import_archive(io.BytesIO(tampered), owner=self.importer)
        matches = [e for e in ctx.exception.errors if e["section"] == "invoice_pdfs"]
        self.assertEqual(len(matches), 1)
        self.assertIn("declares 1 invoice_pdf", json.dumps(matches[0]["errors"]))


class PdfRollbackTests(TestCase):
    def setUp(self):
        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(self.settings(MEDIA_ROOT=str(self.media)))
        owner = make_user("pdf_rollback_owner", UserRole.USER)
        self.admin = make_user("pdf_rollback_admin", UserRole.ADMIN)
        zev = build_populated_zev(owner, meter_prefix="ROLLBACK")
        invoice = _attach_pdf(Invoice.objects.get(zev=zev), PDF + b"invoice")
        credit = Credit.objects.get(zev=zev)
        credit.pdf_file.save(f"credit_{credit.credit_number}.pdf", ContentFile(PDF + b"credit"), save=False)
        Credit.objects.filter(pk=credit.pk).update(pdf_file=credit.pdf_file.name, pdf_status=InvoicePdfStatus.READY)
        self.document, _ = deliver(
            participant=invoice.participant, kind=DocumentKind.OPERATOR, title="Notice", body=PDF + b"notice",
        )
        self.credit_member = credit_pdf_member_name(credit.credit_number)
        self.raw = export_and_clear(zev, ["participants", "invoices", "invoice_pdfs", "delivered_documents"])
        # Leave unrelated, identically numbered files in place during every import.
        for name in (invoice.pdf_file.name, credit.pdf_file.name):
            (self.media / name).write_bytes(b"pre-existing PDF")
        self.before = self.stored_files()

    def stored_files(self):
        return {path: path.read_bytes() for path in self.media.rglob("*") if path.is_file()}

    def assert_rolled_back(self):
        self.assertFalse(Zev.objects.exists())
        self.assertEqual(self.stored_files(), self.before)

    def test_later_invalid_delivery_rolls_back_invoice_and_credit_files(self):
        bad = rewrite_archive(self.raw, replace={delivered_document_member_name(self.document.pk): PDF + b"changed"})
        with self.assertRaises(ImportFailed) as caught:
            import_archive(io.BytesIO(bad), owner=self.admin)
        self.assertIn("sha256", caught.exception.errors[0]["errors"])
        self.assert_rolled_back()

    def test_manifest_failure_rolls_back_all_three_kinds_of_file(self):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        manifest["counts"]["invoice_pdfs"] = 3
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(rewrite_archive(self.raw, replace={"manifest.json": manifest})), owner=self.admin)
        self.assert_rolled_back()

    def test_exception_after_storing_credit_cleans_up_both_writes(self):
        update = QuerySet.update

        def fail_credit_update(queryset, **kwargs):
            if queryset.model is Credit and "pdf_file" in kwargs:
                self.assertEqual(len(self.stored_files()) - len(self.before), 2)
                raise RuntimeError("failed to attach credit")
            return update(queryset, **kwargs)

        with patch.object(QuerySet, "update", fail_credit_update), self.assertRaisesRegex(RuntimeError, "attach credit"):
            import_archive(io.BytesIO(self.raw), owner=self.admin)
        self.assert_rolled_back()

    def test_failure_after_creating_a_credit_file_removes_both_new_files(self):
        chmod = Path.chmod

        def fail_credit(path, *args, **kwargs):
            if path.parent.name == "credits":
                self.assertEqual(path.read_bytes(), PDF + b"credit")
                raise OSError("credit storage unavailable")
            return chmod(path, *args, **kwargs)

        with patch.object(Path, "chmod", fail_credit), self.assertRaisesRegex(OSError, "storage"):
            import_archive(io.BytesIO(self.raw), owner=self.admin)
        self.assert_rolled_back()

    def test_collision_cannot_overwrite_or_remove_an_existing_pdf(self):
        field = Credit._meta.get_field("pdf_file")
        existing = next(name for name in self.before if name.parent.name == "credits")
        with patch.object(field, "generate_filename", return_value=str(existing.relative_to(self.media))):
            with self.assertRaises(FileExistsError):
                import_archive(io.BytesIO(self.raw), owner=self.admin)
        self.assert_rolled_back()

    def test_corrupt_deflate_stream_after_invoice_is_audited_and_rolled_back(self):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            info = archive.getinfo(self.credit_member)
        # Set the first deflate block type to the reserved value 3, before CRC verification.
        damaged = bytearray(self.raw)
        start = info.header_offset + 30
        payload = start + len(info.filename.encode()) + len(info.extra)
        damaged[payload] |= 0b110
        client = APIClient()
        auth(client, self.admin)
        response = client.post(f"{ZEV_URL}/import-archive/", {
            "file": SimpleUploadedFile("damaged.zip", bytes(damaged), content_type="application/zip"),
        }, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["diagnostic"], {"code": "archive_corrupt", "params": {"member": self.credit_member}})
        self.assertTrue(AuditEvent.objects.filter(action_type="zev.import", status=AuditEventStatus.FAILED).exists())
        self.assert_rolled_back()

    def test_rollback_cannot_be_deferred_to_an_outer_transaction(self):
        with transaction.atomic(), self.assertRaises(RuntimeError):
            import_archive(io.BytesIO(self.raw), owner=self.admin)
        self.assert_rolled_back()

    def test_success_keeps_both_new_pdfs_and_the_originals(self):
        result = import_archive(io.BytesIO(self.raw), owner=self.admin)
        self.assertEqual(result["counts"]["invoice_pdfs"], 2)
        for model, suffix in ((Invoice, b"invoice"), (Credit, b"credit")):
            record = model.objects.get(zev_id=result["zev_id"])
            self.assertEqual(record.pdf_status, InvoicePdfStatus.READY)
            with record.pdf_file.open("rb") as handle:
                self.assertEqual(handle.read(), PDF + suffix)
        self.assertEqual(len(self.stored_files()) - len(self.before), 3)
        for path, body in self.before.items():
            self.assertEqual(path.read_bytes(), body)


class PdfCommitTests(TransactionTestCase):
    def test_a_failed_post_commit_callback_does_not_delete_committed_pdfs(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media))
        owner = make_user("pdf_callback_owner", UserRole.ADMIN)
        zev = build_populated_zev(owner, meter_prefix="CALLBACK")
        _attach_pdf(Invoice.objects.get(zev=zev), PDF)
        raw = export_and_clear(zev, ["participants", "invoices", "invoice_pdfs"])

        def fail():
            raise RuntimeError("after commit")

        with patch("zev.transfer.importer.trigger_building_geocode_if_address_present", lambda _: transaction.on_commit(fail)):
            with self.assertRaisesRegex(RuntimeError, "after commit"):
                import_archive(io.BytesIO(raw), owner=owner)
        with Invoice.objects.get().pdf_file.open("rb") as handle:
            self.assertEqual(handle.read(), PDF)


class TransferEndpointInvoicePdfTests(TestCase):
    """The section reaches end to end through the real view, not just the
    library functions above."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("pdf_ep_owner", UserRole.USER)
        cls.admin = make_user("pdf_ep_admin", UserRole.ADMIN)
        create_managed_zev(name="PDF endpoint ZEV", owner=cls.owner)

    def setUp(self):
        self.client = APIClient()

    def test_transfer_sections_lists_invoice_pdfs(self):
        auth(self.client, self.owner)
        response = self.client.get(f"{ZEV_URL}/transfer-sections/")
        self.assertEqual(response.status_code, 200, response.content)
        names = [entry["name"] for entry in response.json()["sections"]]
        self.assertIn("invoice_pdfs", names)

    def test_export_with_invoice_pdfs_contains_the_pdf_member(self):
        zev = build_populated_zev(self.owner, name="Endpoint ZEV", meter_prefix="EPT")
        invoice = Invoice.objects.get(zev=zev)
        _attach_pdf(invoice)
        auth(self.client, self.owner)

        response = self.client.get(
            f"{ZEV_URL}/{zev.id}/export/?sections=zev,participants,invoices,invoice_pdfs"
        )
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertIn(pdf_member_name(invoice.invoice_number), archive.namelist())
