import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from audit.models import AuditEvent
from invoices.models import InvoiceReadingImpact
from metering.models import BoundaryMeter, BoundaryReading, MeterReading, ReconciliationProfile
from testing import factories
from testing.helpers import authenticate, create_managed_zev, make_user
from testing.postgres import blocked_call
from zev.models import MeteringPointType, Zev, ZevAccessGrant, ZevAccessRole, ZevType

HEADER = "meter_id,start,import_kwh,export_kwh,quality\n"
ROW = "MAIN,2026-01-01T00:00:00+01:00,4,0,W\n"
READY = "/api/v1/invoices/invoices/readiness/"
DAY = date(2026, 1, 1)


class BoundaryApiTests(TestCase):
    def setUp(self):
        self.user = make_user("manager")
        self.client = APIClient()
        self.zev = create_managed_zev(
            name="Grid", owner=self.user, zev_type=ZevType.ZEV, start_date=DAY, invoice_prefix="GRID",
        )
        self.point = factories.MeteringPointFactory(zev=self.zev, meter_id="FLAT", secondary_meter_id="SECOND")
        self.url = f"/api/v1/metering/zevs/{self.zev.id}/boundary/"
        self.report = f"/api/v1/metering/zevs/{self.zev.id}/grid-balance/"
        self.params = {"zev_id": str(self.zev.pk), "period_start": "2026-01-01", "period_end": "2026-01-01"}
        authenticate(self.client, self.user)

    def upload(self, csv=HEADER + ROW, token=None):
        data = {"file": SimpleUploadedFile("operator.csv", csv.encode())}
        if token is not None:
            data["preview_token"] = token
        return self.client.post(self.url, data, format="multipart")

    def commit(self, csv=HEADER + ROW):
        preview = self.upload(csv)
        self.assertEqual(preview.status_code, 200, preview.data)
        response = self.upload(csv, preview.data["preview_token"])
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    @override_settings(FILE_UPLOAD_MAX_MEMORY_SIZE=1)
    def test_end_labels_normalized_and_repeated_hour_retained(self):
        csv = HEADER.replace("start", "end") + (
            "MAIN,2026-10-25T02:15:00+02:00,0.0010,4.0,W\n"
            "MAIN,2026-10-25T02:15:00+01:00,1,0.3,E\n"
        )
        self.assertEqual(self.upload(csv).data["estimated"], 1)
        self.assertFalse(BoundaryMeter.objects.exists())
        self.assertEqual(self.commit(csv)["added"], 2)
        self.assertEqual(list(BoundaryReading.objects.order_by("timestamp").values_list("timestamp", flat=True)), [
            datetime(2026, 10, 25, hour, tzinfo=timezone.utc) for hour in (0, 1)
        ])
        self.assertEqual(self.commit(csv)["unchanged"], 2)
        self.assertEqual(BoundaryReading.objects.count(), 2)
        self.assertFalse(MeterReading.objects.exists())

    def test_revisions_and_withdrawal_never_resurrect_stale_evidence(self):
        self.commit()
        first = BoundaryReading.objects.get()
        self.assertEqual(self.commit(HEADER + ROW.replace(",4,", ",5,"))["changed"], 1)
        self.assertEqual(self.commit(HEADER + ROW.replace("MAIN", "NEW"))["changed"], 1)
        self.assertEqual(BoundaryReading.objects.filter(current=False).count(), 2)
        self.assertEqual(BoundaryReading.objects.get(current=True).meter.meter_id, "NEW")
        batch = self.client.get(self.url).json()["batches"][0]
        self.assertEqual((batch["meter_id"], batch["count"]), ("NEW", 1))
        self.assertEqual(self.client.delete(f"{self.url}?batch_id={first.batch_id}&expected_count=1").status_code, 409)
        self.assertEqual(self.client.delete(f"{self.url}?batch_id={batch['batch_id']}&expected_count=1").status_code, 204)
        self.assertFalse(BoundaryReading.objects.filter(current=True).exists())
        self.assertEqual(AuditEvent.objects.filter(zev=self.zev, action_type="boundary.import").count(), 3)
        meter = BoundaryMeter.objects.get(meter_id="NEW")
        for action in ("boundary.import", "boundary.withdraw"):
            event = AuditEvent.objects.get(zev=self.zev, action_type=action, target_id=str(meter.pk))
            self.assertEqual(event.target_type, "metering.BoundaryMeter")
            self.assertEqual(event.metadata_json["batch_id"], batch["batch_id"])
        self.assertFalse(InvoiceReadingImpact.objects.exists())

    def test_one_current_revision_per_slot_across_meters_and_partial_replacements(self):
        self.commit(HEADER + ROW + ROW.replace("00:00:00", "00:15:00"))
        self.commit(HEADER + ROW.replace("MAIN", "NEW"))
        result = self.client.get(self.report, self.params).data
        self.assertEqual(result["days"][0]["meter_ids"], ["MAIN", "NEW"])
        self.assertEqual(result["total"]["missing_boundary"], 94)
        self.assertEqual(result["total"]["missing_internal"], 96)
        self.assertIsNone(result["total"]["residual_kwh"])

    def test_old_batches_remain_reachable_and_only_the_selected_one_is_withdrawn(self):
        self.commit()
        old = BoundaryReading.objects.get()
        for i in range(1, 11):
            BoundaryReading.objects.create(
                meter=old.meter, timestamp=old.timestamp + timedelta(days=i), import_kwh=1, export_kwh=0,
                batch_id=uuid.uuid4(), filename="more.csv", quality="W",
            )
        first = self.client.get(self.url).json()
        self.assertEqual((first["batch_count"], len(first["batches"])), (11, 10))
        second = self.client.get(self.url, {"page": 2}).json()
        self.assertEqual(second["batches"][0]["batch_id"], str(old.batch_id))
        self.assertEqual(self.client.delete(f"{self.url}?batch_id={old.batch_id}&expected_count=1").status_code, 204)
        self.assertEqual(self.client.get(self.url).json(), first)
        self.assertEqual(BoundaryReading.objects.filter(current=True).count(), 10)
        self.assertFalse(BoundaryMeter.objects.get().released)

    def test_withdrawal_checks_the_reviewed_count_and_releases_unused_identities(self):
        self.commit(HEADER + ROW + ROW.replace("00:00:00", "00:15:00"))
        batch = self.client.get(self.url).json()["batches"][0]
        self.commit(HEADER + ROW.replace("MAIN", "NEW"))
        url = f"{self.url}?batch_id={batch['batch_id']}"
        for invalid in (url, f"{self.url}?batch_id=bad&expected_count=1"):
            self.assertEqual(self.client.delete(invalid).data["code"], "boundary_withdrawal")
        self.assertEqual(self.client.delete(url + "&expected_count=2").status_code, 409)
        self.assertEqual(BoundaryReading.objects.filter(current=True).count(), 2)
        self.assertEqual(self.client.delete(url + "&expected_count=1").status_code, 204)
        factories.MeteringPointFactory(meter_id="MAIN")
        self.assertEqual(self.upload().data["code"], "boundary_conflict")
        self.assertTrue(BoundaryMeter.objects.get(meter_id="MAIN").released)
        self.assertEqual(BoundaryReading.objects.filter(current=False).count(), 2)
        self.assertEqual(BoundaryReading.objects.get(current=True).meter.meter_id, "NEW")

    def test_retired_id_can_be_reclaimed_and_a_corrected_community_can_change_type(self):
        self.commit()
        self.commit(HEADER + ROW.replace("MAIN", "NEW"))
        self.assertTrue(BoundaryMeter.objects.get(meter_id="MAIN").released)
        self.commit()
        active = BoundaryReading.objects.get(current=True)
        self.assertFalse(active.meter.released)
        self.assertEqual(self.client.delete(f"{self.url}?batch_id={active.batch_id}&expected_count=1").status_code, 204)
        self.zev.zev_type = ZevType.VZEV
        self.zev.save(update_fields=["zev_type"])
        self.assertEqual(BoundaryReading.objects.filter(current=False).count(), 3)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_blank_means_measured_and_only_new_replacement_values_count(self):
        estimated = ROW.replace("W", "E")
        self.commit(HEADER + estimated)
        result = self.commit(HEADER + estimated + ROW.replace("00:00:00", "00:15:00").replace("W", ""))
        self.assertEqual((result["added"], result["unchanged"], result["estimated"]), (1, 1, 0))
        self.assertEqual(BoundaryReading.objects.filter(quality="W").count(), 1)
        event = AuditEvent.objects.filter(action_type="boundary.import").order_by("-created_at").first()
        self.assertEqual(event.metadata_json["estimated"], 0)

    def test_preview_binds_file_scope_and_current_versions(self):
        token = self.upload().data["preview_token"]
        self.assertEqual(self.upload(HEADER + ROW.replace(",4,", ",5,"), token).data["code"], "boundary_stale")
        self.commit(HEADER + ROW.replace(",4,", ",9,"))
        self.assertEqual(self.upload(token=token).data["code"], "boundary_stale")
        self.assertEqual(BoundaryReading.objects.get().import_kwh, Decimal(9))

    def test_recheck_access_after_waiting_and_rollback_on_failed_audit(self):
        token = self.upload().data["preview_token"]
        with patch("metering.views_boundary.lock_meter_identities", side_effect=lambda: ZevAccessGrant.objects.all().delete()):
            self.assertEqual(self.upload(token=token).status_code, 403)
        self.assertFalse(BoundaryReading.objects.exists())
        with patch("metering.views_boundary.record_audit_event", side_effect=RuntimeError("failed audit")):
            with self.assertRaises(RuntimeError):
                self.commit()
        self.assertFalse(BoundaryMeter.objects.exists())

    def test_rejects_bad_file_as_a_whole(self):
        self.assertEqual(self.upload(HEADER + ROW * 2).data["params"], {"row": 3})
        for csv in (
            HEADER + ROW * 2, HEADER.replace("_kwh", "_kw") + ROW, HEADER + ROW + ROW.replace("MAIN", "OTHER"),
            HEADER + ROW.replace("+01:00", ""), HEADER + ROW.replace("00:00:00", "00:01:00"),
            HEADER + ROW.replace("W", "21"), HEADER + ROW.replace(",4,", ",-1,"),
            HEADER + ROW.replace(",4,", ",1.00001,"), HEADER + ROW.replace(",0,", ",,"),
        ):
            with self.subTest(csv=csv):
                self.assertEqual(self.upload(csv).data["code"], "boundary_format")
        self.assertFalse(BoundaryMeter.objects.exists())

    @override_settings(IMPORT_MAX_ROWS=1)
    def test_import_limits(self):
        csv = HEADER + ROW + ROW.replace("00:00:00", "00:15:00")
        self.assertEqual(self.upload(csv).data["code"], "boundary_limit")
        with patch("metering.boundary.MAX_GRID_BYTES", 10):
            self.assertEqual(self.upload().data["code"], "boundary_limit")

    def test_primary_and_alias_collisions_in_both_directions(self):
        for occupied in ("FLAT", "SECOND"):
            self.assertEqual(self.upload(HEADER + ROW.replace("MAIN", occupied)).data["code"], "boundary_conflict")
        self.commit()
        other = factories.ZevFactory(zev_type=ZevType.ZEV)
        with self.assertRaises(ValidationError):
            factories.MeteringPointFactory(zev=other, meter_id="MAIN")
        with self.assertRaises(ValidationError):
            factories.MeteringPointFactory(zev=other, secondary_meter_id="MAIN")
        with self.assertRaises(ValidationError):
            BoundaryMeter.objects.create(zev=other, meter_id="MAIN")
        response = self.client.patch(
            f"/api/v1/zev/zevs/{self.zev.pk}/", {"zev_type": "vzev"}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "boundary_history")
        self.zev.zev_type = ZevType.VZEV
        with self.assertRaises(ValidationError):
            self.zev.save(update_fields=["zev_type"])

    def test_profiles_cannot_change_allocation_or_cross_groups(self):
        profile = {"id": str(self.point.pk), "valid_from": "2026-01-01", "valid_to": None, "signed": True}
        self.assertEqual(self.client.put(self.url, profile, format="json").status_code, 400)
        self.point.meter_type = MeteringPointType.BIDIRECTIONAL
        self.point.save()
        other = factories.MeteringPointFactory()
        for changes, status in (({"id": str(other.pk)}, 404), ({"valid_to": "2025-01-01"}, 400), ({}, 204)):
            self.assertEqual(self.client.put(self.url, {**profile, **changes}, format="json").status_code, status)
        with patch("metering.views_boundary.lock_meter_identities") as lock:
            response = self.client.put(self.url, {**profile, "unrelated": "private"}, format="json")
        self.assertEqual(response.status_code, 204)
        lock.assert_not_called()
        event = AuditEvent.objects.filter(action_type="boundary.profile").latest("created_at")
        self.assertEqual(event.metadata_json, profile)
        self.assertTrue(self.client.get(self.url).json()["meters"][0]["signed"])
        self.assertFalse(self.point.assignments.exists())
        response = self.client.patch(
            f"/api/v1/zev/metering-points/{self.point.pk}/", {"meter_type": "consumption"}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "boundary_reset_profile")
        profile.update(valid_from=None, signed=False)
        self.assertEqual(self.client.put(self.url, profile, format="json").status_code, 204)
        self.assertFalse(ReconciliationProfile.objects.exists())

    def test_scoped_read_only_advisory_and_vzev_exclusion(self):
        self.commit()
        other = factories.ZevFactory(owner=self.user)
        self.assertEqual(self.client.get(f"/api/v1/metering/zevs/{other.pk}/boundary/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/metering/zevs/{other.pk}/grid-balance/", self.params).status_code, 404)
        for params in ({}, {**self.params, "period_end": "2027-01-02"}, {**self.params, "period_end": "2025-12-31"}):
            self.assertEqual(self.client.get(self.report, params).data["code"], "boundary_period")
        viewer = make_user("viewer")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
        authenticate(self.client, viewer)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.upload().status_code, 403)
        self.assertIn("total", self.client.get(self.report, self.params).json())
        participant = make_user("member")
        factories.ParticipantFactory(zev=self.zev, user=participant)
        outsider = make_user("outsider")
        factories.ZevFactory(owner=outsider)
        for user in (participant, outsider):
            authenticate(self.client, user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.client.get(self.report, self.params).status_code, 403)
            self.assertEqual(self.upload().status_code, 403)
            self.assertEqual(self.client.delete(f"{self.url}?batch_id={uuid.uuid4()}").status_code, 403)

    def test_complete_warning_preserves_readiness_and_approval(self):
        invoice = factories.InvoiceFactory(zev=self.zev, period_start=DAY, period_end=DAY)
        detail = f"/api/v1/invoices/invoices/{invoice.pk}/"
        actions = self.client.get(detail).json()["allowed_actions"]
        self.assertIn("approve", actions)
        start = datetime(2025, 12, 31, 23, tzinfo=timezone.utc)
        stamps = [start + timedelta(minutes=15 * i) for i in range(96)]
        MeterReading.objects.bulk_create([
            MeterReading(metering_point=self.point, timestamp=ts, energy_kwh=4) for ts in stamps
        ])
        before = self.client.get(READY, self.params).json()
        self.commit(HEADER + "".join(f"MAIN,{ts.isoformat()},5,0,W\n" for ts in stamps))
        self.assertTrue(self.client.get(self.report, self.params).json()["total"]["warning"])
        self.assertEqual(before, self.client.get(READY, self.params).json())
        self.assertEqual(self.client.get(detail).json()["allowed_actions"], actions)
        self.assertEqual(self.client.post(f"{detail}approve/").status_code, 200)
        self.commit(HEADER + ROW)
        self.assertFalse(InvoiceReadingImpact.objects.exists())

    def test_disabled_community_preserves_read_only_access(self):
        self.zev.disabled_at = datetime.now(timezone.utc)
        self.zev.save()
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.upload().status_code, 400)
        authenticate(self.client, factories.AdminFactory())
        self.assertEqual(self.commit()["added"], 1)


class BoundaryLockTests(TransactionTestCase):
    def test_profile_waits_for_type_change_and_rechecks_meter_type(self):
        if connection.vendor != "postgresql":
            self.skipTest("Requires independent PostgreSQL transactions.")
        manager = make_user("manager")
        zev = create_managed_zev(name="Grid", owner=manager, zev_type=ZevType.ZEV)
        point = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.BIDIRECTIONAL)
        client = APIClient()
        authenticate(client, manager)

        def set_signed():
            return client.put(f"/api/v1/metering/zevs/{zev.pk}/boundary/", {
                "id": str(point.pk), "signed": True, "valid_from": None, "valid_to": None,
            }, format="json")

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                point.meter_type = MeteringPointType.CONSUMPTION
                point.save(update_fields=["meter_type"])
                result = blocked_call(pool, set_signed, "zev_meteringpoint")
            self.assertEqual(result.result(timeout=10).data["code"], "boundary_profile")
        self.assertFalse(ReconciliationProfile.objects.filter(metering_point=point).exists())

    def test_type_change_rechecks_after_first_grid_meter_commits(self):
        if connection.vendor != "postgresql":
            self.skipTest("Requires independent PostgreSQL transactions.")
        zev = factories.ZevFactory(zev_type=ZevType.ZEV)
        stale = Zev.objects.get(pk=zev.pk)
        stale.zev_type = ZevType.VZEV
        stale.clean()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                BoundaryMeter.objects.create(zev=zev, meter_id="NEW-GRID")
                result = blocked_call(pool, lambda: stale.save(update_fields=["zev_type"]), "zev_zev")
            with self.assertRaises(ValidationError):
                result.result(timeout=10)
        zev.refresh_from_db()
        self.assertEqual(zev.zev_type, ZevType.ZEV)
