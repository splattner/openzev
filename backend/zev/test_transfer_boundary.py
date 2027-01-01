"""Physical grid evidence and revisions belong only to the readings selection."""

import io
import json
import uuid
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal

from django.test import TestCase

from accounts.models import UserRole
from invoices.models import BankTransaction, Payment
from metering.models import BoundaryMeter, BoundaryReading, MeterReading, ReconciliationProfile
from testing.helpers import create_managed_zev, make_user
from zev.models import MeteringPoint, MeteringPointType, Zev, ZevType
from zev.test_transfer import as_format_version, build_populated_zev, export_and_clear, rewrite_archive
from zev.transfer import ArchiveError, ImportFailed, import_archive
from zev.transfer.schema import BOUNDARY_CONFIG_FILE, BOUNDARY_READINGS_FILE, MANIFEST_NAME


class BoundaryTransferTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("boundary_transfer", UserRole.ADMIN)
        zev = create_managed_zev(name="Grid", owner=cls.owner, zev_type=ZevType.ZEV)
        point = MeteringPoint.objects.create(
            zev=zev, meter_id="HOUSE", meter_type=MeteringPointType.BIDIRECTIONAL,
        )
        ReconciliationProfile.objects.create(metering_point=point, signed=True, valid_from=date(2026, 1, 1))
        cls.batch = uuid.uuid4()
        cls.old_batch = uuid.uuid4()
        for identity, current in (("OLD", False), ("NEW", True)):
            meter = BoundaryMeter.objects.create(zev=zev, meter_id=identity, released=not current)
            BoundaryReading.objects.create(
                meter=meter, timestamp=datetime(2026, 1, 10, 12, 15, tzinfo=timezone.utc),
                import_kwh=Decimal("4.1234"), export_kwh=Decimal("0.7500"), quality="E" if current else "W",
                filename="in,out.csv", batch_id=cls.batch if current else cls.old_batch, current=current,
            )
        cls.raw = export_and_clear(zev)
        with zipfile.ZipFile(io.BytesIO(cls.raw)) as archive:
            cls.manifest = json.loads(archive.read(MANIFEST_NAME))
            cls.rows = archive.read(BOUNDARY_READINGS_FILE)
            cls.config = json.loads(archive.read(BOUNDARY_CONFIG_FILE))

    def test_revisions_keep_their_own_grid_meter_and_profile_links(self):
        summary = import_archive(io.BytesIO(self.raw), owner=self.owner)
        self.assertEqual(summary["counts"]["boundary_readings"], 2)
        self.assertEqual(summary["counts"]["boundary_meters"], 2)
        self.assertEqual(summary["counts"]["boundary_profiles"], 1)
        self.assertEqual(summary["counts"]["readings"], 0)
        self.assertFalse(MeterReading.objects.exists())
        self.assertEqual(BoundaryReading.objects.get(current=False).meter.meter_id, "OLD")
        active = BoundaryReading.objects.get(current=True)
        self.assertEqual(active.meter.meter_id, "NEW")
        self.assertEqual((active.batch_id, active.filename, active.quality), (self.batch, "in,out.csv", "E"))
        self.assertEqual((active.import_kwh, active.export_kwh), (Decimal("4.1234"), Decimal("0.7500")))
        profile = ReconciliationProfile.objects.get()
        self.assertEqual(profile.metering_point.meter_id, "HOUSE")
        self.assertTrue(profile.signed)
        self.assertEqual(profile.valid_from, date(2026, 1, 1))
        self.assertIsNone(profile.valid_to)

    def test_readings_without_settings_still_belong_to_a_physical_zev(self):
        result = import_archive(io.BytesIO(self.raw), owner=self.owner, sections=["participants", "metering_points", "readings"])
        self.assertEqual(Zev.objects.get(pk=result["zev_id"]).zev_type, ZevType.ZEV)
        self.assertEqual(BoundaryReading.objects.count(), 2)

    def test_structure_only_import_omits_grid_meters_and_profiles(self):
        result = import_archive(io.BytesIO(self.raw), owner=self.owner, sections=["zev", "participants", "metering_points"])
        self.assertNotIn("boundary_readings", result["counts"])
        self.assertFalse(BoundaryMeter.objects.exists())
        self.assertFalse(ReconciliationProfile.objects.exists())

    def test_explicit_vzev_settings_reject_grid_evidence(self):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            settings = json.loads(archive.read("zev.json"))
        settings["zev_type"] = ZevType.VZEV
        raw = rewrite_archive(self.raw, replace={"zev.json": settings})
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(raw), owner=self.owner)
        self.assertFalse(Zev.objects.exists())

    def test_version_17_still_imports_without_grid_evidence(self):
        import_archive(io.BytesIO(as_format_version(self.raw, 17)), owner=self.owner)
        self.assertTrue(MeteringPoint.objects.filter(meter_id="HOUSE").exists())
        self.assertFalse(BoundaryMeter.objects.exists())
        self.assertFalse(ReconciliationProfile.objects.exists())

    def test_format_19_keeps_bank_payments_without_grid_members(self):
        source = build_populated_zev(self.owner)
        raw = as_format_version(export_and_clear(source), 19)
        import_archive(io.BytesIO(raw), owner=self.owner)
        self.assertEqual(BankTransaction.objects.get().payments.get().source, Payment.Source.BANK_FILE)
        self.assertFalse(BoundaryReading.objects.exists())

    def test_format_20_restores_bank_payments_and_grid_evidence_together(self):
        source = build_populated_zev(self.owner)
        source.zev_type = ZevType.ZEV
        source.save()
        meter = BoundaryMeter.objects.create(zev=source, meter_id="GRID")
        BoundaryReading.objects.create(
            meter=meter, timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc), import_kwh=4, export_kwh=0,
            batch_id=self.batch, filename="grid.csv", quality="W",
        )
        raw = as_format_version(export_and_clear(source), 20)
        summary = import_archive(io.BytesIO(raw), owner=self.owner)
        restored = Zev.objects.get(pk=summary["zev_id"])
        self.assertEqual(restored.boundary_meters.get().readings.get().batch_id, self.batch)
        self.assertEqual(restored.bank_transactions.get().payments.get().source, Payment.Source.BANK_FILE)

    def test_missing_count_rejected(self):
        del self.manifest["counts"]["boundary_readings"]
        raw = rewrite_archive(self.raw, replace={MANIFEST_NAME: self.manifest})
        with self.assertRaisesRegex(ArchiveError, "boundary_readings"):
            import_archive(io.BytesIO(raw), owner=self.owner)

    def test_invalid_archive_rows_roll_back_the_zev(self):
        for old, new in (
            (b"False", b"True"),  # old and new meter both current at one instant
            (str(self.old_batch).encode(), str(self.batch).encode()),  # withdrawal must target one meter
            (b"OLD,", b"FOREIGN,"),
            (b"12:15:00", b"12:14:00"),
            (b"2026-01-10", b"1899-01-10"),
            (b"4.1234", b"4.12345"),
            (b",E,", b",T,"),
        ):
            with self.subTest(row=old):
                self.assertIn(old, self.rows)
                raw = rewrite_archive(self.raw, replace={BOUNDARY_READINGS_FILE: self.rows.replace(old, new)})
                with self.assertRaises(ImportFailed):
                    import_archive(io.BytesIO(raw), owner=self.owner)
                self.assertFalse(Zev.objects.exists())

    def test_boundary_id_cannot_shadow_an_existing_secondary_id(self):
        other = create_managed_zev(name="Other")
        MeteringPoint.objects.create(zev=other, meter_id="OTHER", secondary_meter_id="NEW")
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(self.raw), owner=self.owner)
        self.assertFalse(BoundaryMeter.objects.exists())
        self.assertEqual(Zev.objects.count(), 1)

    def test_retired_grid_id_can_be_reused_but_active_readings_cannot_be_released(self):
        for meter in self.config["meters"]:
            with self.subTest(meter=meter["meter_id"]):
                meter["released"] = not meter["released"]
                tampered = rewrite_archive(self.raw, replace={BOUNDARY_CONFIG_FILE: self.config})
                with self.assertRaises(ImportFailed):
                    import_archive(io.BytesIO(tampered), owner=self.owner)
                meter["released"] = not meter["released"]
        other = create_managed_zev(name="Other")
        MeteringPoint.objects.create(zev=other, meter_id="OLD")
        import_archive(io.BytesIO(self.raw), owner=self.owner)
        self.assertTrue(BoundaryMeter.objects.get(meter_id="OLD").released)

    def test_invalid_service_window_rolls_back(self):
        self.config["profiles"][0]["valid_to"] = "2025-12-31"
        raw = rewrite_archive(self.raw, replace={BOUNDARY_CONFIG_FILE: self.config})
        with self.assertRaises(ImportFailed):
            import_archive(io.BytesIO(raw), owner=self.owner)
        self.assertFalse(Zev.objects.exists())
