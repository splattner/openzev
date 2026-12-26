"""The delivery consumer can publish only the scope proved by the sealed original."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from invoices.engine import lock_invoice_generation
from invoices.models import InvoiceStatus, Payment
from invoices.test_helpers import make_invoice
from invoices.workflow import correct_invoice
from metering.importers import sdatch_importer as readings
from metering.models import ImportLog, MeterReading
from metering.reception import delivery, jobs, routing
from metering.reception.envelope import InvalidEnvelope
from metering.reception.intake import Refused
from metering.reception.models import SdatIntake, SdatMandate, SdatRoute
from notifications.models import Notification
from testing.factories import MeteringPointAssignmentFactory, ParticipantFactory
from testing.helpers import create_managed_zev, make_user
from testing.postgres import blocked_call
from testing.sdat import CONS_ID, PROD_ID, build_e66, quarter_block
from zev.models import MeteringPoint, Zev


class DeliveryFixture:
    now = datetime(2026, 12, 23, 12, tzinfo=UTC)
    root, profile = "ValidatedMeteredData_16", "1p6"

    def setUp(self):
        self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        self.user = make_user("delivery_owner")
        self.local = create_managed_zev(name="Local", owner=self.user)
        self.other = create_managed_zev(name="Other")
        self.route = SdatRoute.objects.create(
            endpoint="test", sender="12X-PARTY-A-000K", receiver="12X-PARTY-C-0008",
            sender_role="MDR", receiver_role="DEC", document_type="E66", process="E88",
            profile=self.profile, web_enabled=True, valid_from=self.now - timedelta(days=2),
            valid_to=self.now + timedelta(days=2),
        )
        for zev, source in ((self.local, CONS_ID), (self.other, PROD_ID)):
            MeteringPoint.objects.create(zev=zev, meter_id=source, meter_type="consumption")
            SdatMandate.objects.create(
                route=self.route, zev=zev, source=source, direction="consumption",
                valid_from=self.route.valid_from, valid_to=self.route.valid_to, reference="test",
                supply_from=date(2025, 1, 1), supply_to=date(2025, 12, 31), allow_partition=True,
            )

    def store(self, *, web=False, settlement=False, invalid=False, incomplete=False):
        blocks = [
            quarter_block(source, "2025-06-02T22:00:00Z", 1, doc=doc)
            for source, doc in [(CONS_ID, "original-a"), (PROD_ID, "original-b")]
        ]
        if web:
            blocks = blocks[:1]
        raw = build_e66(blocks, delivery_id="global-key", root=self.root)
        if incomplete:
            raw = raw.replace(b"22:15:00Z", b"22:30:00Z")
        if invalid:
            raw = raw.replace(blocks[-1].encode(), blocks[-1].replace(">KWH<", ">secret-value<").encode())
        if settlement:
            self.route.receiver_role = "CEM"
            self.route.process = "C40"
            self.route.save()
            self.route.mandates.update(community_id="123456-LEG123", community_type="CT01")
            raw = raw.replace(b">DEC<", b">CEM<").replace(
                b"<rsm:ebIXCode>E88</rsm:ebIXCode>", b"<rsm:VSENationalCode>C40</rsm:VSENationalCode>",
            ).replace(
                b"</rsm:Product>",
                b"</rsm:Product><rsm:Community><rsm:CommunityID>123456-LEG123</rsm:CommunityID>"
                b'<rsm:CommunityType codeListAgency="260"><rsm:VSENationalCode>CT01</rsm:VSENationalCode>'
                b"</rsm:CommunityType></rsm:Community>",
            )
        digest = sha256(raw).hexdigest()
        item = SdatIntake.objects.create(
            route=self.route, channel="web" if web else "sftp",
            transport_id="private-transfer", received_at=self.now, sealed_at=self.now, state="inspecting",
            actor=self.user if web else None, zev=self.local if web else None,
            period_start=date(2025, 6, 3), period_end=date(2025, 6, 3),
            sha256=digest, length=len(raw), offset=len(raw), expires_at=self.route.valid_to,
            token=uuid4(), due_at=self.now + timedelta(minutes=5),
        )
        item.chunks.create(offset=0, data=raw, sha256=digest)
        self.adopt(item)
        return item.deliveries.get(zev=self.local)

    def adopt(self, item):
        header, manifest = routing.inspect(item)
        routing.adopt(item.pk, item.token, header, manifest)
        item.refresh_from_db()


class DeliveryTests(DeliveryFixture, TestCase):
    def test_only_local_readings_with_local_provenance_once(self):
        row = self.store()
        member = ParticipantFactory(zev=self.local, user=make_user("holder"), valid_from=date(2025, 1, 1))
        MeteringPointAssignmentFactory(
            metering_point=self.local.metering_points.get(), participant=member, valid_from=member.valid_from,
        )
        with self.captureOnCommitCallbacks(execute=True):
            result_id = delivery.consume_readings(row.pk)
            self.assertEqual(delivery.consume_readings(row.pk), result_id)
            self.assertFalse(Notification.objects.exists())
        self.assertCountEqual(
            Notification.objects.values_list("recipient_id", "type"),
            [(member.user_id, "metering.data"), (self.user.pk, "import.finished")],
        )
        row.refresh_from_db()
        self.assertEqual(row.result_id, result_id)
        self.assertIsNotNone(row.consumed_at)
        self.assertEqual(row.consumer_error, "")
        log = ImportLog.objects.get()
        self.assertEqual(log.pk, result_id)
        self.assertIsNone(log.imported_by)
        self.assertEqual(log.zev, self.local)
        self.assertEqual(log.result_status, "accepted")
        self.assertEqual(log.source_delivery["delivery_id"], str(row.pk))
        record = MeterReading.objects.get()
        self.assertEqual(record.metering_point.zev, self.local)
        self.assertEqual(record.source_meter_id, CONS_ID)
        self.assertEqual(record.source_delivery_id, str(row.pk))
        for secret in ("original-", "global-key", "private-transfer", PROD_ID, self.route.sender, self.route.receiver):
            self.assertNotIn(secret, str(vars(log)))
            self.assertNotIn(secret, str(vars(record)))

    def test_rejected_pickup_notifies_local_manager_once(self):
        row = self.store(incomplete=True)
        with self.captureOnCommitCallbacks(execute=True):
            result = delivery.consume_readings(row.pk)
            self.assertEqual(delivery.consume_readings(row.pk), result)
        notice = Notification.objects.get()
        self.assertEqual((notice.recipient, notice.type, notice.target_id), (self.user, "import.failed", str(result)))
        self.assertFalse(MeterReading.objects.exists())

    def test_superseded_or_failed_attempt_stops_before_parsing(self):
        row = self.store()
        row.consumer_attempt = 2
        row.save()
        with patch.object(readings, "prepare_sdatch") as prepare:
            self.assertIsNone(delivery.consume_readings(row.pk, attempt=1))
            row.consumer_error = "consumer_failed"
            row.save()
            self.assertIsNone(delivery.consume_readings(row.pk, attempt=2))
            prepare.assert_not_called()

    def test_confirmed_mapping_is_local_to_upload_and_preserves_observed_id(self):
        point = self.local.metering_points.get()
        point.meter_id = "local-alias"
        point.save()
        row = self.store(web=True)
        self.assertEqual(row.consumer_error, "mapping")
        with self.assertRaises(Refused):
            delivery.consume_readings(row.pk)
        routing.confirm(row, row.proposals[0]["id"], point.pk, SimpleNamespace(user=self.user))
        result = delivery.consume_readings(row.pk)
        self.assertEqual(ImportLog.objects.get(pk=result).imported_by, self.user)
        record = MeterReading.objects.get()
        self.assertEqual(record.source_meter_id, CONS_ID)
        self.assertEqual(record.metering_point, point)
        point.refresh_from_db()
        self.assertFalse(point.secondary_meter_id)

    def test_schema_rejection_in_the_last_partition_withholds_every_delivery(self):
        with self.assertRaisesRegex(InvalidEnvelope, "^invalid_schema$"):
            self.store(invalid=True)
        self.assertFalse(SdatIntake.objects.get().deliveries.exists())
        self.assertFalse(ImportLog.objects.exists())
        self.assertFalse(MeterReading.objects.exists())

    def test_revocation_between_parse_and_commit_stops_only_its_own_community(self):
        row = self.store()
        original = readings.prepare_sdatch

        def revoke(zev):
            def prepare(*args, **kwargs):
                plan = original(*args, **kwargs)
                self.route.mandates.filter(zev=zev).update(revoked_at=timezone.now())
                return plan
            return patch.object(readings, "prepare_sdatch", side_effect=prepare)

        sibling = row.intake.deliveries.get(zev=self.other)
        with revoke(self.other), self.assertRaises(Refused):
            delivery.consume_readings(sibling.pk)
        self.assertFalse(ImportLog.objects.exists())
        self.assertFalse(MeterReading.objects.exists())
        self.other.disabled_at = timezone.now()
        self.other.save()
        self.assertIsNotNone(delivery.consume_readings(row.pk))

    def test_restore_of_one_community_leaves_the_other_delivery_alone(self):
        row = self.store()
        routing.invalidate_for_restore(self.other.pk)
        self.assertEqual(list(row.intake.deliveries.all()), [row])
        self.assertFalse(self.route.mandates.filter(zev=self.other, revoked_at=None).exists())
        self.assertIsNotNone(delivery.consume_readings(row.pk))

    def test_pending_delivery_finishes_under_a_renewed_mandate(self):
        row = self.store()
        old = self.route.mandates.get(zev=self.local)
        self.route.mandates.filter(pk=old.pk).update(revoked_at=timezone.now())
        jobs.consume(row.pk)
        row.refresh_from_db()
        self.assertEqual((row.consumer_error, row.consumer_attempt), ("not_authorised", 0))
        self.assertTrue(row.can_retry_readings)
        old.pk = uuid4()
        old.save(force_insert=True)
        jobs.consume(row.pk)  # not due yet
        self.assertFalse(ImportLog.objects.exists())
        row.intake.deliveries.update(consumer_due_at=timezone.now())
        with patch("metering.tasks.consume_sdat_readings.delay") as queued:
            jobs.sweep()
        self.assertIn(str(row.pk), [call.args[0] for call in queued.call_args_list])
        jobs.consume(row.pk)
        row.refresh_from_db()
        self.assertEqual((row.consumer_error, row.result_id), ("", ImportLog.objects.get().pk))

    def test_original_goes_once_every_community_has_its_readings(self):
        row = self.store()
        delivery.consume_readings(row.pk)
        self.assertTrue(row.intake.chunks.exists())
        delivery.consume_readings(row.intake.deliveries.get(zev=self.other).pk)
        item = SdatIntake.objects.get()
        self.assertFalse(item.chunks.exists())
        self.assertIsNotNone(item.purged_at)
        # The result stays visible without the original or the authority.
        self.route.mandates.update(revoked_at=timezone.now())
        client = APIClient()
        client.force_authenticate(self.user)
        self.assertTrue(client.get(f"/api/v1/metering/sdat-intakes/{row.pk}/").json()["consumed_at"])
        listed = client.get("/api/v1/metering/sdat-intakes/", {"zev_id": self.local.pk}).json()["items"]
        self.assertEqual([entry["id"] for entry in listed], [str(row.pk)])
        self.assertEqual(delivery.consume_readings(row.pk), ImportLog.objects.get(zev=self.local).pk)

    def test_rejected_readings_keep_the_original_for_diagnosis(self):
        row = self.store(web=True, incomplete=True)
        delivery.consume_readings(row.pk)
        self.assertTrue(row.intake.chunks.exists())

    def test_original_and_manifests_are_reverified_before_import(self):
        row = self.store()
        row.manifest[0]["ordinal"] = 1
        row.save()
        with self.assertRaisesRegex(Refused, "checksum"):
            delivery.consume_readings(row.pk)
        row.manifest[0]["ordinal"] = 0
        row.manifest[0]["sha256"] = "0" * 64
        row.sha256 = routing.scoped_hash(row.manifest)
        row.save()
        with self.assertRaisesRegex(Refused, "checksum"):
            delivery.consume_readings(row.pk)
        self.assertFalse(ImportLog.objects.exists())

    def test_settlement_grant_includes_local_block_only_and_commits_once(self):
        row = self.store(settlement=True)
        result = uuid4()
        calls = []

        def prepare(metadata, pairs):
            calls.append(metadata)
            self.assertEqual(metadata.delivery_id, row.pk)
            self.assertEqual(metadata.sha256, row.sha256)
            self.assertNotIn("global-key", str(metadata))
            (block, point_id), = pairs
            self.assertEqual(point_id, self.local.metering_points.get().pk)
            self.assertEqual(block.source, CONS_ID)
            self.assertNotIn(PROD_ID.encode(), block.xml)
            return lambda: result

        with self.assertRaises(Refused):
            delivery.consume_readings(row.pk)
        with self.assertRaises(Refused):
            delivery.consume_settlement(row.pk, self.other.pk, prepare)
        for _ in range(2):
            self.assertEqual(delivery.consume_settlement(row.pk, self.local.pk, prepare), result)
        self.assertEqual(len(calls), 1)
        self.assertFalse(ImportLog.objects.exists())
        self.assertFalse(MeterReading.objects.exists())

    def test_failed_settlement_does_not_offer_readings_retry(self):
        row = self.store(settlement=True)
        row.consumer_error = "consumer_failed"
        row.save(update_fields=["consumer_error"])
        client = APIClient()
        client.force_authenticate(self.user)
        url = f"/api/v1/metering/sdat-intakes/{row.pk}/"
        response = client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("resume", response.json()["actions"])
        self.assertFalse(response.json()["processing"])
        self.assertEqual(client.post(url + "resume/").status_code, 403)
        row.refresh_from_db()
        self.assertEqual(row.consumer_error, "consumer_failed")

    def test_settlement_original_corruption_before_any_consumer_access(self):
        row = self.store(settlement=True)
        row.intake.chunks.update(sha256="0" * 64)
        with self.assertRaises(Refused):
            delivery.consume_settlement(row.pk, self.local.pk, self.fail)

    def test_settlement_requires_full_consumption_and_live_authority_at_publication(self):
        row = self.store(settlement=True)
        with self.assertRaises(Refused):
            delivery.consume_settlement(row.pk, self.local.pk, lambda metadata, pairs: self.fail)

        def withdraw(metadata, pairs):
            list(pairs)
            self.route.mandates.filter(zev=self.local).update(revoked_at=timezone.now())
            return self.fail

        with self.assertRaises(Refused):
            delivery.consume_settlement(row.pk, self.local.pk, withdraw)
        row.refresh_from_db()
        self.assertIsNone(row.consumed_at)

    def test_projection_follows_the_expanded_limit_not_the_upload_limit(self):
        row = self.store()
        with (patch.object(readings, "MAX_SDAT_DECOMPRESSED_BYTES", 128),
              self.assertRaisesRegex(Refused, "projection_too_large")):
            delivery.consume_readings(row.pk)
        self.assertFalse(ImportLog.objects.exists())
        with patch.object(readings, "MAX_SDAT_BYTES", 128):
            delivery.consume_readings(row.pk)
        self.assertEqual(ImportLog.objects.get().result_status, "accepted")

    def test_consumer_failure_rolls_back_readings_and_allows_retry(self):
        row = self.store()
        with self.captureOnCommitCallbacks(execute=True):
            with patch.object(delivery, "record_audit_event", side_effect=RuntimeError), self.assertRaises(RuntimeError):
                delivery.consume_readings(row.pk)
        row.refresh_from_db()
        self.assertFalse(Notification.objects.exists())
        self.assertIsNone(row.consumed_at)
        self.assertFalse(MeterReading.objects.exists())
        self.assertFalse(ImportLog.objects.exists())
        self.assertIsNotNone(delivery.consume_readings(row.pk))


class Edition2p0Tests(DeliveryFixture, TestCase):
    now = datetime(2027, 4, 13, 12, tzinfo=UTC)
    root, profile = "ValidatedMeteredData", "2p0"

    def test_imports_local_readings(self):
        row = self.store()
        log = ImportLog.objects.get(pk=delivery.consume_readings(row.pk))
        self.assertEqual(log.result_status, "accepted")
        self.assertEqual(MeterReading.objects.get().metering_point.zev, self.local)

    def test_schema_checks_every_block_before_routing(self):
        with self.assertRaisesRegex(InvalidEnvelope, "invalid_schema"):
            self.store(invalid=True)
        self.assertFalse(SdatIntake.objects.get().deliveries.exists())

    def test_routes_community_readings_to_settlement(self):
        self.assertEqual(self.store(settlement=True).consumer, "settlement")


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL transaction locks")
class DeliveryLockTests(DeliveryFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.row = self.store()
        self.member = ParticipantFactory(zev=self.local, valid_from=date(2025, 1, 1))
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))

    def start_publication(self):
        return blocked_call(self.pool, lambda: delivery.consume_readings(self.row.pk), "pg_advisory_xact_lock(")

    def test_writing_readings_holds_no_lock_that_others_wait_for(self):
        # Writing can take minutes. The identity, route, receipt and capacity locks must stay free.
        elsewhere = self.other.metering_points.get()
        write = readings._PreparedImport.commit

        def others():
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")
            try:
                elsewhere.save()
                MeteringPoint.objects.create(zev=self.local, meter_id="new-point", meter_type="consumption")
                again = SdatIntake.objects.get()
                again.pk, again.transport_id, again.token = uuid4(), "next-transfer", uuid4()
                again.state, again.document_key = "inspecting", None
                again.save(force_insert=True)
                chunk = SdatIntake.objects.exclude(pk=again.pk).get().chunks.get()
                again.chunks.create(offset=0, data=chunk.data, sha256=chunk.sha256)
                self.adopt(again)
                self.route.mandates.filter(zev=self.other).update(revoked_at=self.now)
                return again.state
            finally:
                connection.close()

        def commit(prepared, **kwargs):
            result = write(prepared, **kwargs)
            self.assertEqual(self.pool.submit(others).result(timeout=20), "duplicate")
            return result

        with patch.object(readings._PreparedImport, "commit", commit):
            self.assertIsNotNone(delivery.consume_readings(self.row.pk))
        self.assertEqual(MeterReading.objects.count(), 1)

    def test_revocation_while_writing_rolls_everything_back(self):
        write = readings._PreparedImport.commit

        def revoke():
            try:
                self.route.mandates.filter(zev=self.local).update(revoked_at=self.now)
            finally:
                connection.close()

        def commit(prepared, **kwargs):
            result = write(prepared, **kwargs)
            self.pool.submit(revoke).result(timeout=20)
            return result

        with patch.object(readings._PreparedImport, "commit", commit), self.assertRaises(Refused):
            delivery.consume_readings(self.row.pk)
        self.row.refresh_from_db()
        self.assertIsNone(self.row.consumed_at)
        self.assertFalse(MeterReading.objects.exists() or ImportLog.objects.exists())

    def test_generation_can_number_while_publication_waits(self):
        with transaction.atomic():
            lock_invoice_generation(self.local.pk, self.member.pk)
            pending = self.start_publication()
            self.local.next_invoice_number()
        self.assertEqual(pending.result(timeout=10), ImportLog.objects.get().pk)

    def test_credit_can_number_while_publication_waits(self):
        period = date(2025, 6, 1), date(2025, 6, 30)
        invoice = make_invoice(self.local, self.member, InvoiceStatus.PAID, period)
        Payment.objects.create(invoice=invoice, amount_chf=invoice.total_chf, paid_on=period[1])
        allocate = Zev.next_credit_note_number

        def number(zev):
            self.pending = self.start_publication()
            return allocate(zev)

        with patch.object(Zev, "next_credit_note_number", number):
            correct_invoice(invoice, kind="adjustment", reason="Overcharged", amount_chf=Decimal("30"))
        self.assertEqual(self.pending.result(timeout=10), ImportLog.objects.get().pk)
