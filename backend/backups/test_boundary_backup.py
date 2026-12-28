"""Grid readings remain scoped and retain revision history through raw restore."""

import uuid
from datetime import date, datetime, timezone

from django.test import TestCase
from django.utils.timezone import now

from backups import restore, restore_zev
from backups.test_archive import build
from backups.test_restore_instance import before_grid, lines, put_lines, restore_from as restore_instance, tamper
from backups.test_restore_zev import restore_from, zev_rows
from metering.models import BoundaryMeter, BoundaryReading, ReconciliationProfile
from testing.helpers import create_managed_zev
from zev.models import MeteringPoint, Zev, ZevType
from zev.purge import purge_zev


class BoundaryBackupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        zev = create_managed_zev(name="Grid", zev_type=ZevType.ZEV)
        cls.zev_id = zev.pk
        point = MeteringPoint.objects.create(zev=zev, meter_id="INSIDE")
        ReconciliationProfile.objects.create(metering_point=point, valid_from=date(2026, 1, 1))
        meter = BoundaryMeter.objects.create(zev=zev, meter_id="GRID")
        for current in (False, True):
            BoundaryReading.objects.create(
                meter=meter, timestamp=datetime(2026, 1, 2, 8, tzinfo=timezone.utc),
                import_kwh="4.0000" if current else "5.0000", export_kwh="0.0000",
                batch_id=uuid.uuid4(), quality="W", filename="grid.csv", current=current,
            )
        cls.raw, _ = build()
        cls.original = zev_rows(cls.zev_id)

    def test_pre_grid_restore_clears_only_the_target_community_grid_data(self):
        other = create_managed_zev(name="Other", zev_type=ZevType.ZEV)
        point = MeteringPoint.objects.create(zev=other, meter_id="OTHER")
        raw, _ = build("zev", other)
        profile = ReconciliationProfile.objects.create(metering_point=point, valid_from=date(2026, 1, 1))
        old = tamper(raw, before_grid)
        restore_from(old, other.pk, force=True, dry_run=True)
        restore_from(old, other.pk, force=True)
        self.assertFalse(ReconciliationProfile.objects.filter(pk=profile.pk).exists())
        self.assertEqual(zev_rows(self.zev_id), self.original)

    def test_pre_grid_instance_backup_clears_later_grid_data(self):
        BoundaryMeter.objects.all().delete()
        ReconciliationProfile.objects.all().delete()
        raw, _ = build()
        zev = Zev.objects.get(pk=self.zev_id)
        BoundaryMeter.objects.create(zev=zev, meter_id="LATER")
        ReconciliationProfile.objects.create(metering_point=zev.metering_points.get(), signed=True)
        old = tamper(raw, before_grid)
        restore_instance(old, force=True, dry_run=True)
        self.assertTrue(BoundaryMeter.objects.exists())
        restore_instance(old, force=True)
        self.assertFalse(BoundaryMeter.objects.exists())
        self.assertFalse(ReconciliationProfile.objects.exists())
        self.assertTrue(Zev.objects.filter(pk=self.zev_id).exists())

    def test_purge_then_restore_preserves_keys_and_revisions(self):
        zev = Zev.objects.get(pk=self.zev_id)
        zev.disabled_at = now()
        zev.save()
        purge_zev(zev)
        for model in (BoundaryReading, BoundaryMeter, ReconciliationProfile):
            self.assertFalse(model.objects.exists())
        restore_from(self.raw, self.zev_id)
        self.assertEqual(zev_rows(self.zev_id), self.original)

    def test_conflicts_in_both_directions_are_never_forceable(self):
        other = create_managed_zev(name="Other", zev_type=ZevType.ZEV)
        BoundaryMeter.objects.all().delete()
        MeteringPoint.objects.filter(meter_id="INSIDE").update(meter_id="RENAMED")
        MeteringPoint.objects.create(zev=other, meter_id="OTHER", secondary_meter_id="GRID")
        BoundaryMeter.objects.create(zev=other, meter_id="INSIDE")
        plan = restore_from(self.raw, self.zev_id, dry_run=True, force=True).plan
        self.assertTrue(plan["blocked"])
        self.assertEqual([item["kind"] for item in plan["conflicts"]], ["meter_id_owned_by_other_zev"] * 2)
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(self.raw, self.zev_id, force=True)

    def test_a_batch_cannot_merge_two_revisions_or_delivery_times(self):
        def merge(members, manifest):
            name = f"zevs/{self.zev_id}/readings.jsonl"
            rows = lines(members, name)
            first, last = (row["fields"] for row in rows)
            first["batch_id"] = last["batch_id"]
            if repeated:
                first["created_at"] = last["created_at"]
            else:
                first["timestamp"] = "2026-01-02T08:15:00Z"
                first["created_at"] = "2026-01-03T08:15:00Z"
            put_lines(members, name, rows)

        for repeated in (True, False):
            with self.subTest(repeated=repeated), self.assertRaisesRegex(restore.RestoreError, "grid meter"):
                restore_from(tamper(self.raw, merge), self.zev_id, force=True)
            self.assertEqual(zev_rows(self.zev_id), self.original)

    def test_invalid_grid_instant_rolls_back_both_restore_modes(self):
        def shift(members, manifest):
            name = f"zevs/{self.zev_id}/readings.jsonl"
            rows = lines(members, name)
            rows[0]["fields"]["timestamp"] = "2026-01-02T08:01:00Z"
            put_lines(members, name, rows)

        damaged = tamper(self.raw, shift)
        for action, args in ((restore_from, (self.zev_id,)), (restore_instance, ())):
            with self.subTest(mode=action.__module__):
                with self.assertRaisesRegex(restore.RestoreError, "grid meter"):
                    action(damaged, *args, force=True)
                self.assertEqual(zev_rows(self.zev_id), self.original)
