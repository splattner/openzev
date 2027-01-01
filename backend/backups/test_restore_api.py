"""Restore API: admin-only, per-ZEV only, dry-run by default, and honest about what it refuses."""

import tempfile
import uuid
from unittest import mock, skipUnless

from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import AppSettings, UserRole
from audit.models import AuditEvent
from backups import retention, tasks
from backups.fixtures import build_world
from backups.models import BackupDestination, BackupJob, BackupJobStatus, RestoreJob
from backups.serializers import RestoreJobCreateSerializer
from invoices.models import Credit, Invoice
from testing.helpers import authenticate, make_user
from zev.test_manager_concurrency import contend

BASE = "/api/v1/backups"


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL transaction locks")
class RestoreAdmissionTests(TransactionTestCase):
    def setUp(self):
        AppSettings.load()
        self.admin = make_user("restore_admin", UserRole.ADMIN)
        self.target = str(uuid.uuid4())
        self.manifest = {"zevs": [{"id": self.target, "name": "Purged"}]}

    def preview(self, backup):
        client = APIClient()
        client.force_authenticate(self.admin)
        return client.post(f"{BASE}/restores/", {
            "source_backup_id": str(backup.pk), "target_zev_id": self.target,
        }, format="json")

    def test_deletion_waits_for_restore_admission_then_respects_its_claim(self):
        backup = BackupJob.objects.create(status="completed", manifest_json=self.manifest)
        with mock.patch.object(tasks.run_restore_job, "delay"), \
                mock.patch.object(retention, "delete_from_destination") as delete:
            accepted, deleted = contend(
                lambda: self.preview(backup),
                lambda: retention.delete_artifact(backup, reason=retention.REASON_MANUAL),
            )
        self.assertEqual(accepted.status_code, 202)
        self.assertIsNone(deleted)
        delete.assert_not_called()

    def test_two_archives_cannot_queue_restores_for_the_same_absent_community(self):
        first, second = [BackupJob.objects.create(status="completed", manifest_json=self.manifest) for _ in range(2)]
        with mock.patch.object(tasks.run_restore_job, "delay") as delay:
            accepted, refused = contend(lambda: self.preview(first), lambda: self.preview(second))
        self.assertEqual((accepted.status_code, refused.status_code), (202, 409))
        self.assertEqual(refused.data["code"], "backup_restore_active")
        self.assertEqual(RestoreJob.objects.get().source_backup_id, first.pk)
        delay.assert_called_once_with(str(accepted.data["id"]))


class RestoreApiTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.world = build_world()

    def setUp(self):
        self.dest_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dest_dir.cleanup)
        self.client = APIClient()
        authenticate(self.client, self.world.admin)
        self.destination = BackupDestination.objects.create(name="disk", kind="local", path=self.dest_dir.name)
        self.backup = self.completed_backup()

    def completed_backup(self, **kwargs) -> BackupJob:
        job = BackupJob.objects.create(destination=self.destination, **kwargs)
        tasks.execute_backup_job(job.pk)
        job.refresh_from_db()
        return job

    def create(self, payload, *, base=None):
        """Post, then run the callback the view registered for after commit."""
        body = {"source_backup_id": str(self.backup.pk), "target_zev_id": str(self.world.alpha.pk), **(base or {}), **payload}
        with mock.patch("backups.views.transaction.on_commit") as on_commit, \
                mock.patch.object(tasks.run_restore_job, "delay") as delay:
            response = self.client.post(f"{BASE}/restores/", body, format="json")
            for call in on_commit.call_args_list:
                call.args[0]()
        return response, delay


class PermissionTests(RestoreApiTestCase):
    def endpoints(self):
        job = RestoreJob.objects.create(target_zev_id=self.world.alpha.pk, source_backup=self.backup)
        return [("get", f"{BASE}/restores/"), ("post", f"{BASE}/restores/"), ("get", f"{BASE}/restores/{job.pk}/")]

    def test_every_endpoint_refuses_anonymous_callers(self):
        anonymous = APIClient()
        for method, url in self.endpoints():
            with self.subTest(method=method, url=url):
                self.assertIn(getattr(anonymous, method)(url, {}, format="json").status_code, (401, 403))

    def test_every_endpoint_refuses_owners_and_participants(self):
        """An owner restoring "their" community would act on rows from a snapshot of every community."""
        endpoints = self.endpoints()
        for user in (self.world.owner, self.world.member):
            client = APIClient()
            authenticate(client, user)
            for method, url in endpoints:
                with self.subTest(role=user.role, method=method, url=url):
                    self.assertEqual(getattr(client, method)(url, {}, format="json").status_code, 403)


class CreateTests(RestoreApiTestCase):
    def test_a_restore_defaults_to_a_dry_run(self):
        response, delay = self.create({})
        self.assertEqual(response.status_code, 202, response.content)
        self.assertTrue(response.data["dry_run"])
        self.assertFalse(response.data["force"])
        self.assertEqual(response.data["status"], "queued")
        self.assertEqual(response.data["target_zev_name"], "Alpha")
        job = RestoreJob.objects.get(pk=response.data["id"])
        self.assertEqual(job.requester_id, self.world.admin.pk)
        delay.assert_called_once_with(str(job.pk))

    def test_a_real_restore_takes_the_safety_backup_destination_from_the_source_backup(self):
        response, _ = self.create({"dry_run": False})
        self.assertEqual(response.status_code, 202, response.content)
        job = RestoreJob.objects.get(pk=response.data["id"])
        self.assertFalse(job.dry_run)
        self.assertEqual(job.safety_destination_id, self.destination.pk)

    def test_a_file_deleted_between_validation_and_claim_cannot_start_a_restore(self):
        validate = RestoreJobCreateSerializer.validate

        def delete_after_validation(serializer, attrs):
            data = validate(serializer, attrs)
            BackupJob.objects.filter(pk=self.backup.pk).update(artifact_deleted_at=timezone.now())
            return data

        with mock.patch.object(RestoreJobCreateSerializer, "validate", delete_after_validation):
            response, delay = self.create({"dry_run": False})
        self.assertEqual(response.status_code, 400)
        self.assertIn("source_backup_id", response.data)
        self.assertFalse(RestoreJob.objects.exists())
        delay.assert_not_called()

    def test_safety_destination_must_still_exist_be_enabled_and_have_the_same_address_at_admission(self):
        validate = RestoreJobCreateSerializer.validate
        for change in ({"enabled": False}, {"path": "/moved"}, None):
            dest = BackupDestination.objects.create(name=str(uuid.uuid4()), path=self.dest_dir.name)

            def change_destination(serializer, attrs):
                data = validate(serializer, attrs)
                target = BackupDestination.objects.filter(pk=dest.pk)
                if change:
                    target.update(**change)
                else:
                    target.delete()
                return data

            with mock.patch.object(RestoreJobCreateSerializer, "validate", change_destination):
                response, delay = self.create({"dry_run": False, "safety_destination_id": str(dest.pk)})
            self.assertEqual(response.status_code, 400)
            self.assertIn("safety_destination_id", response.data)
            delay.assert_not_called()
        self.assertFalse(RestoreJob.objects.exists())

    def test_an_older_manifest_name_does_not_prevent_applying_the_verified_archive(self):
        self.backup = self.completed_backup(scope="zev", zev=self.world.alpha)
        self.backup.manifest_json["zevs"][0]["name"] = "Before the snapshot"
        self.backup.save(update_fields=["manifest_json"])
        preview, _ = self.create({})
        tasks.execute_restore_job(preview.data["id"])
        response, _ = self.create({"dry_run": False, "preview_id": preview.data["id"]})
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(response.data["target_zev_name"], "Alpha")
        self.assertEqual(response.data["plan_json"], {})
        event = AuditEvent.objects.get(action_type="restore.created", target_id=response.data["id"])
        self.assertEqual(event.metadata_json["preview_id"], str(preview.data["id"]))
        tasks.execute_restore_job(response.data["id"])
        self.assertEqual(RestoreJob.objects.get(pk=response.data["id"]).status, "completed")

    def test_a_disabled_source_can_be_previewed_then_restored_to_an_enabled_safety_destination(self):
        BackupDestination.objects.filter(pk=self.destination.pk).update(enabled=False)
        preview, _ = self.create({})
        self.assertEqual(preview.status_code, 202, preview.content)
        tasks.execute_restore_job(preview.data["id"])
        job = RestoreJob.objects.get(pk=preview.data["id"])
        self.assertEqual(job.status, BackupJobStatus.COMPLETED)
        self.assertIsNone(job.safety_destination_id)
        self.assertIsNone(job.safety_backup_id)
        for fields in ({}, {"safety_destination_id": str(self.destination.pk)}):
            response, delay = self.create({"dry_run": False, **fields})
            self.assertEqual(response.status_code, 400)
            self.assertIn("safety_destination_id", response.data)
            delay.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            other = BackupDestination.objects.create(name="other", path=directory)
            response, _ = self.create({
                "dry_run": False, "safety_destination_id": str(other.pk), "preview_id": preview.data["id"],
            })
            self.assertEqual(response.status_code, 202, response.content)
            tasks.execute_restore_job(response.data["id"])
            restored = RestoreJob.objects.get(pk=response.data["id"])
            self.assertEqual(restored.status, BackupJobStatus.COMPLETED)
            self.assertEqual(restored.safety_backup.destination_id, other.pk)

    def test_apply_rejects_a_preview_for_another_backup_target_or_requester(self):
        preview, _ = self.create({})
        tasks.execute_restore_job(preview.data["id"])
        other = self.completed_backup()
        apply = {"dry_run": False, "force": True, "preview_id": preview.data["id"]}
        for changes in (
            {"source_backup_id": str(other.pk)}, {"target_zev_id": str(self.world.beta.pk)},
            {"preview_id": str(uuid.uuid4())},
        ):
            response, delay = self.create({**apply, **changes})
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.data["code"], "backup_restore_preview_stale")
            delay.assert_not_called()
        RestoreJob.objects.filter(pk=preview.data["id"]).update(requester=self.world.owner)
        response, delay = self.create(apply)
        self.assertEqual(response.status_code, 409)
        delay.assert_not_called()
        self.assertFalse(RestoreJob.objects.filter(dry_run=False).exists())

    def test_a_recreation_preview_cannot_authorize_a_replacement(self):
        preview = RestoreJob.objects.create(
            target_zev_id=self.world.alpha.pk, requester=self.world.admin, source_backup=self.backup,
            status="completed", dry_run=True,
            plan_json={"loss_digest": "unused", "zev": {
                "id": str(self.world.alpha.pk), "name": self.world.alpha.name, "exists_now": False, "current_name": "",
            }},
        )
        response, delay = self.create({"preview_id": str(preview.pk), "dry_run": False, "force": True})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "backup_restore_preview_stale")
        delay.assert_not_called()
        self.assertFalse(RestoreJob.objects.filter(dry_run=False).exists())

    def test_renaming_the_target_while_queued_invalidates_the_confirmed_name(self):
        preview, _ = self.create({})
        tasks.execute_restore_job(preview.data["id"])
        response, _ = self.create({"preview_id": preview.data["id"], "dry_run": False})
        self.assertEqual(response.status_code, 202, response.content)
        self.world.alpha.name = "Changed while queued"
        self.world.alpha.save(update_fields=["name"])
        with self.assertRaisesMessage(tasks.RestoreRefused, "changed since the preview"):
            tasks.execute_restore_job(response.data["id"])
        self.world.alpha.refresh_from_db()
        self.assertEqual(self.world.alpha.name, "Changed while queued")
        job = RestoreJob.objects.get(pk=response.data["id"])
        self.assertEqual(job.status, BackupJobStatus.FAILED)
        self.assertTrue(job.plan_json["blocked"])
        self.assertEqual(job.plan_json["zev"]["current_name"], "Changed while queued")
        self.assertIsNone(job.safety_backup_id)

    def test_disabling_a_safety_destination_after_submission_stops_the_restore(self):
        other = BackupDestination.objects.create(name="other", path=self.dest_dir.name)
        response, _ = self.create({"dry_run": False, "safety_destination_id": str(other.pk)})
        self.assertEqual(response.status_code, 202)
        BackupDestination.objects.filter(pk=other.pk).update(enabled=False)
        self.world.alpha.name = "Keep this name"
        self.world.alpha.save(update_fields=["name"])
        with mock.patch.object(tasks, "store_archive") as store, self.assertRaisesMessage(tasks.RestoreError, "disabled"):
            tasks.execute_restore_job(response.data["id"])
        store.assert_not_called()
        self.world.alpha.refresh_from_db()
        self.assertEqual(self.world.alpha.name, "Keep this name")
        job = RestoreJob.objects.get(pk=response.data["id"])
        self.assertEqual(job.status, BackupJobStatus.FAILED)
        self.assertEqual(job.safety_backup.status, BackupJobStatus.FAILED)

    def test_a_real_restore_refuses_when_the_safety_backup_cannot_be_encrypted(self):
        cases = [
            ([], True, "backup_encryption_required"),
            (["too-short"], False, "backup_encryption_invalid"),
        ]
        for keys, required, code in cases:
            with self.subTest(code=code), override_settings(
                BACKUP_ENCRYPTION_KEYS=keys, BACKUP_REQUIRE_ENCRYPTION=required,
            ):
                response, delay = self.create({"dry_run": False})
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.data["code"], code)
                self.assertTrue(response.data["detail"])
                self.assertFalse(RestoreJob.objects.exists())
                self.assertFalse(AuditEvent.objects.filter(action_type="restore.created").exists())
                delay.assert_not_called()

    @override_settings(BACKUP_ENCRYPTION_KEYS=[], BACKUP_REQUIRE_ENCRYPTION=True)
    def test_preview_and_recreation_need_no_safety_backup_key(self):
        BackupDestination.objects.filter(pk=self.destination.pk).update(enabled=False)
        preview, _ = self.create({"dry_run": True})
        self.assertEqual(preview.status_code, 202)
        RestoreJob.objects.all().delete()
        zev_id = self.world.alpha.pk
        Credit.objects.filter(zev=self.world.alpha).delete()
        Invoice.objects.filter(zev=self.world.alpha).delete()
        self.world.alpha.delete()
        recreation, _ = self.create({"dry_run": False, "target_zev_id": str(zev_id)})
        self.assertEqual(recreation.status_code, 202, recreation.content)
        self.assertIsNone(RestoreJob.objects.get(pk=recreation.data["id"]).safety_destination_id)

    def test_the_response_says_which_backup_it_came_from(self):
        response, _ = self.create({})
        self.assertEqual(response.data["source_archive_name"], self.backup.archive_name)
        self.assertEqual(response.data["source_created_at"], self.backup.manifest_json["created_at"])

    def test_force_is_recorded(self):
        response, _ = self.create({"dry_run": False, "force": True})
        self.assertTrue(RestoreJob.objects.get(pk=response.data["id"]).force)

    def test_creation_is_audited_as_queued_on_the_community(self):
        self.create({"dry_run": False})
        event = AuditEvent.objects.get(action_type="restore.created")
        self.assertEqual((event.status, event.action_category), ("queued", "system"))
        self.assertEqual(event.zev_id, self.world.alpha.pk)
        self.assertFalse(event.metadata_json["dry_run"])

    def test_naming_the_whole_instance_is_an_error_not_a_downgrade(self):
        response, delay = self.create({"mode": "instance"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("management command", str(response.data["mode"]))
        delay.assert_not_called()
        self.assertFalse(RestoreJob.objects.exists())

    def test_validation(self):
        failed = self.completed_backup()
        BackupJob.objects.filter(pk=failed.pk).update(status=BackupJobStatus.FAILED)
        other = BackupDestination.objects.create(name="off", kind="local", path=self.dest_dir.name, enabled=False)
        cases = {
            "unknown backup": ({"source_backup_id": str(uuid.uuid4())}, "source_backup_id"),
            "backup that did not complete": ({"source_backup_id": str(failed.pk)}, "source_backup_id"),
            "community the backup lacks": ({"target_zev_id": str(uuid.uuid4())}, "target_zev_id"),
            "no backup": ({"source_backup_id": None}, "source_backup_id"),
            "unknown safety destination": ({"dry_run": False, "safety_destination_id": str(uuid.uuid4())}, "safety_destination_id"),
            "disabled safety destination": ({"dry_run": False, "safety_destination_id": str(other.pk)}, "safety_destination_id"),
        }
        for label, (payload, field) in cases.items():
            with self.subTest(label):
                response, delay = self.create(payload)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.data)
                delay.assert_not_called()
        self.assertFalse(RestoreJob.objects.exists())

    def test_a_backup_of_another_community_cannot_restore_this_one(self):
        raw_backup = self.completed_backup(scope="zev", zev=self.world.beta)
        response, _ = self.create({"source_backup_id": str(raw_backup.pk)})
        self.assertEqual(response.status_code, 400)
        self.assertIn("target_zev_id", response.data)
        response, _ = self.create({"source_backup_id": str(raw_backup.pk), "target_zev_id": str(self.world.beta.pk)})
        self.assertEqual(response.status_code, 202)

    def test_a_real_restore_needs_a_safety_destination_when_the_backups_own_is_gone(self):
        BackupDestination.objects.filter(pk=self.destination.pk).delete()
        response, _ = self.create({"dry_run": False})
        self.assertEqual(response.status_code, 400)
        self.assertIn("safety_destination_id", response.data)

    def test_a_preview_needs_no_safety_destination(self):
        BackupDestination.objects.filter(pk=self.destination.pk).delete()
        response, _ = self.create({"dry_run": True})
        self.assertEqual(response.status_code, 202, response.content)

    def test_a_safety_destination_can_be_chosen(self):
        chosen = BackupDestination.objects.create(name="other", kind="local", path=self.dest_dir.name)
        response, _ = self.create({"dry_run": False, "safety_destination_id": str(chosen.pk)})
        self.assertEqual(RestoreJob.objects.get(pk=response.data["id"]).safety_destination_id, chosen.pk)

    def test_a_second_restore_of_the_same_community_is_a_conflict_while_one_is_active(self):
        first, _ = self.create({})
        self.assertEqual(first.status_code, 202)
        second, delay = self.create({})
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.data["code"], "backup_restore_active")
        delay.assert_not_called()
        # Another community is unaffected.
        third, _ = self.create({"target_zev_id": str(self.world.beta.pk)})
        self.assertEqual(third.status_code, 202)

    def test_a_finished_restore_does_not_block_the_next(self):
        first, _ = self.create({})
        RestoreJob.objects.filter(pk=first.data["id"]).update(status=BackupJobStatus.COMPLETED)
        second, _ = self.create({})
        self.assertEqual(second.status_code, 202)

    def test_a_broker_outage_fails_the_job_and_returns_503_never_a_202(self):
        with mock.patch("backups.views.transaction.on_commit", side_effect=lambda fn: fn()), \
                mock.patch.object(tasks.run_restore_job, "delay", side_effect=RuntimeError("broker down")), \
                self.assertLogs("backups.views", level="ERROR"):
            response = self.client.post(
                f"{BASE}/restores/",
                {"source_backup_id": str(self.backup.pk), "target_zev_id": str(self.world.alpha.pk)},
                format="json",
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["code"], "backup_restore_enqueue_failed")
        job = RestoreJob.objects.get()
        self.assertEqual(job.status, BackupJobStatus.FAILED)
        self.assertIsNotNone(job.completed_at)
        self.assertNotIn("broker down", job.error_message)
        self.assertTrue(AuditEvent.objects.filter(action_type="restore.failed").exists())

    def test_a_lost_broker_acknowledgement_cannot_fail_a_claimed_restore(self):
        def claimed(job_id):
            RestoreJob.objects.filter(pk=job_id).update(status=BackupJobStatus.RUNNING, started_at=timezone.now())
            raise RuntimeError("acknowledgement lost")

        with mock.patch("backups.views.transaction.on_commit", side_effect=lambda fn: fn()), \
                mock.patch.object(tasks.run_restore_job, "delay", side_effect=claimed), \
                self.assertLogs("backups.views", level="ERROR"):
            response = self.client.post(
                f"{BASE}/restores/",
                {"source_backup_id": str(self.backup.pk), "target_zev_id": str(self.world.alpha.pk), "dry_run": False},
                format="json",
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["status"], BackupJobStatus.RUNNING)
        self.assertFalse(AuditEvent.objects.filter(action_type="restore.failed").exists())


class ReadTests(RestoreApiTestCase):
    def test_the_list_is_newest_first_and_can_be_filtered_by_community(self):
        old = RestoreJob.objects.create(target_zev_id=self.world.alpha.pk, source_backup=self.backup)
        new = RestoreJob.objects.create(target_zev_id=self.world.beta.pk, source_backup=self.backup)
        rows = self.client.get(f"{BASE}/restores/").data
        self.assertEqual([r["id"] for r in rows], [str(new.pk), str(old.pk)])
        only_alpha = self.client.get(f"{BASE}/restores/", {"zev_id": str(self.world.alpha.pk)}).data
        self.assertEqual([r["id"] for r in only_alpha], [str(old.pk)])

    def test_the_list_rejects_a_malformed_zev_id(self):
        response = self.client.get(f"{BASE}/restores/", {"zev_id": "abc"})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json(), {"zev_id": ["Must be a valid UUID."]})

    def test_the_limit_is_clamped(self):
        for _ in range(3):
            RestoreJob.objects.create(target_zev_id=self.world.alpha.pk)
        self.assertEqual(len(self.client.get(f"{BASE}/restores/", {"limit": 2}).data), 2)
        self.assertEqual(len(self.client.get(f"{BASE}/restores/", {"limit": "junk"}).data), 3)
        self.assertEqual(len(self.client.get(f"{BASE}/restores/", {"limit": 0}).data), 1)

    def test_the_detail_carries_the_plan_for_polling(self):
        job = RestoreJob.objects.create(
            target_zev_id=self.world.alpha.pk, source_backup=self.backup, status="completed",
            plan_json={"blocked": False, "conflicts": []},
        )
        data = self.client.get(f"{BASE}/restores/{job.pk}/").data
        self.assertEqual(data["plan_json"], {"blocked": False, "conflicts": []})
        self.assertEqual(data["status"], "completed")

    def test_an_unknown_job_is_a_404(self):
        self.assertEqual(self.client.get(f"{BASE}/restores/{uuid.uuid4()}/").status_code, 404)

    def test_a_restore_can_be_run_end_to_end_from_the_api_created_job(self):
        response, _ = self.create({"dry_run": True})
        tasks.execute_restore_job(response.data["id"])
        data = self.client.get(f"{BASE}/restores/{response.data['id']}/").data
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["plan_json"]["zev"]["name"], "Alpha")
        self.assertFalse(data["plan_json"]["blocked"])
