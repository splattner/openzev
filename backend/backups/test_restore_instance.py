"""Whole-instance restore: a round trip is exact, and every refusal changes nothing.

The property that matters is the second one. A restore that half-applies is worse
than no restore: it leaves an instance that is neither the old state nor the
backup. So most tests here corrupt or mis-target an archive and then assert that
the database (and storage) are exactly as they were.
"""

import hashlib
import io
import json
import tempfile
import uuid
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.apps import apps
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from accounts import mfa
from accounts.models import TotpDevice, User, VatRate
from audit.models import AuditEvent, AuditEventSource
from backups import archive, crypto, restore, storage
from backups.fixtures import PDF_BYTES, SUPPLEMENTARY_KEY, build_world
from backups.registry import backed_up_labels
from backups.test_archive import KEY, build
from config.logging import Event
from exports.models import ExportJob
from invoices.models import EmailLog, Invoice
from metering.models import MeterReading, SdatRoute
from zev.models import Zev
from zev.transfer import build_archive as build_transfer_archive
from testing.helpers import create_managed_zev, make_user


def snapshot() -> dict[str, list[dict]]:
    """Every backed-up row, field for field — timestamps and primary keys included."""
    result = {}
    for label in sorted(backed_up_labels()):
        model = apps.get_model(label)
        fields = [f.name for f in model._meta.concrete_fields if f.serialize]
        rows = []
        queryset = model._base_manager.order_by("pk")
        if label == "audit.AuditEvent":
            # A restore records itself in the trail; that is tested on its own.
            queryset = queryset.exclude(action_type=restore.ACTION_RESTORED)
        for obj in queryset:
            rows.append({"pk": obj.pk, **{name: plain_value(getattr(obj, model._meta.get_field(name).attname)) for name in fields}})
        result[label] = rows
    return result


def plain_value(value):
    # PostgreSQL returns binary columns as memoryview, which setUpTestData cannot
    # deep-copy per test; bytes compare the same.
    return bytes(value) if isinstance(value, memoryview) else value


def wipe():
    """A blank instance: no rows in any backed-up table, no invoice PDFs in storage."""
    for invoice in Invoice.objects.exclude(pdf_file=""):
        default_storage.delete(invoice.pdf_file.name)
    ExportJob.objects.all().delete()
    restore._clear()


def restore_from(raw: bytes, **options):
    return restore.restore_instance(io.BytesIO(raw), **options)


def tamper(raw: bytes, edit) -> bytes:
    """Rewrite an archive after ``edit(members, manifest)`` and keep its checksums honest.

    Corruption is tested separately; this builds archives that *verify* but are
    wrong, which is what an attacker or a bug in a future writer would produce.
    """
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        members = {name: zf.read(name) for name in zf.namelist() if name != archive.MANIFEST_NAME}
        manifest = json.loads(zf.read(archive.MANIFEST_NAME))
    edit(members, manifest)
    for name in set(manifest["members"]) - set(members):
        del manifest["members"][name]
    for name, data in members.items():
        entry = manifest["members"].setdefault(name, {})
        entry["sha256"] = hashlib.sha256(data).hexdigest()
        entry["bytes"] = len(data)
        if name.endswith(".jsonl"):
            entry["records"] = data.count(b"\n")
            key = name[: -len(".jsonl")]
            if key in manifest["counts"]:
                manifest["counts"][key] = entry["records"]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
        zf.writestr(archive.MANIFEST_NAME, json.dumps(manifest))
    return out.getvalue()


def lines(members, name):
    return [json.loads(line) for line in members[name].decode().splitlines() if line]


def put_lines(members, name, records):
    members[name] = ("\n".join(json.dumps(r) for r in records) + "\n").encode()


def before_grid(members, manifest):
    manifest["migrations"]["metering"].remove(restore._GRID_MIGRATION)


def before_browser_sessions(members, manifest):
    manifest["migrations"]["accounts"].remove(restore._SESSION_MIGRATION)


def before_sdat_reception(members, manifest):
    before_grid(members, manifest)
    for name in (restore._SDAT_MIGRATION, restore._CSV_MIGRATION, restore._TIMESTAMP_MIGRATION):
        manifest["migrations"]["metering"].remove(name)
    for name in members:
        if name.endswith("import_logs.jsonl"):
            rows = lines(members, name)
            for row in rows:
                del row["fields"]["csv_decision"]
                del row["fields"]["timestamp_position"]
            put_lines(members, name, rows)


def create_sdat_mandate(zev):
    now = timezone.now()
    route = SdatRoute.objects.create(
        endpoint="inbox", sender="12X-PARTY-A-000K", receiver="12X-PARTY-C-0008",
        sender_role="MDR", receiver_role="DEC", document_type="E66", process="E88", profile="1p6",
        valid_from=now, valid_to=now + timedelta(days=1),
    )
    return route.mandates.create(
        zev=zev, reference="test", source="CH9999901234500000000000000000001", direction="consumption",
        valid_from=route.valid_from, valid_to=route.valid_to, supply_from=now.date(), supply_to=now.date(),
    )


class RestoreTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.world = build_world()
        cls.raw, cls.manifest = build()
        cls.original = snapshot()
        cls.pdf_names = [i.pdf_file.name for i in Invoice.objects.exclude(pdf_file="")]
        cls.alpha_pdf = cls.world.alpha_invoice.pdf_file.name
        cls.beta_pdf = next(name for name in cls.pdf_names if name != cls.alpha_pdf)

    def setUp(self):
        # Storage is not transactional, so put back what a test may have removed.
        self.addCleanup(self._restore_pdfs)

    def _restore_pdfs(self):
        for name in self.pdf_names:
            if not default_storage.exists(name):
                default_storage.save(name, io.BytesIO(PDF_BYTES if "alpha" in name else PDF_BYTES + b"beta"))


class RoundTripTests(RestoreTestCase):
    def test_restore_with_new_signing_keys_preserves_all_rows(self):
        self.assertNotIn("jwt_signing_key", self.manifest["secret_fingerprints"])
        wipe()
        with override_settings(
            SECRET_KEY="new-django-key", JWT_SIGNING_KEY="new-jwt-key",
            SIMPLE_JWT={**settings.SIMPLE_JWT, "SIGNING_KEY": "new-jwt-key"},
        ):
            restore_from(self.raw)
        self.assertEqual(snapshot(), self.original)

    def test_provider_and_link_keys_are_checked_per_record_before_commit(self):
        from accounts.models import OAuthProvider
        from invoices.models import InvoiceAccessToken
        from zev.models import ParticipantOnboardingToken

        old = settings.CREDENTIAL_ENCRYPTION_KEYS[0]
        new = Fernet.generate_key().decode()
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new, old]):
            provider = OAuthProvider.objects.get()
            provider.client_secret = "replacement"
            provider.save()
            mixed, manifest = build()
        fingerprints = manifest["secret_fingerprints"]["credential_encryption_keys"]
        self.assertEqual(fingerprints, [crypto.key_fingerprint(key) for key in (new, old)])
        before = snapshot()
        for keys in ([], [new], [old], [old, new, "malformed"]):
            for dry_run in (True, False):
                with override_settings(CREDENTIAL_ENCRYPTION_KEYS=keys), self.assertRaisesMessage(
                    restore.RestoreError, "CREDENTIAL_ENCRYPTION_KEYS",
                ) as error:
                    restore_from(mixed, dry_run=dry_run, force=True)
                for key in (old, new):
                    self.assertEqual(crypto.key_fingerprint(key) in str(error.exception), key not in keys)
                    self.assertNotIn(key, str(error.exception))
                if "malformed" in keys:
                    self.assertIn("valid Fernet keys", str(error.exception))
                self.assertEqual(snapshot(), before)
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new, old]):
            restore_from(mixed, force=True)
            self.assertEqual(OAuthProvider.objects.get().client_secret, "replacement")
            self.assertEqual(InvoiceAccessToken.objects.get().secret, "s" * 32)
            self.assertEqual(ParticipantOnboardingToken.objects.get().secret, "o" * 32)
            call_command("rotate_credential_key", stdout=StringIO())
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new]):
            call_command("rotate_credential_key", "--check-only", stdout=StringIO())
            self.assertEqual(InvoiceAccessToken.objects.get().secret, "s" * 32)
            self.assertEqual(ParticipantOnboardingToken.objects.get().secret, "o" * 32)

    def test_wider_email_log_accepts_an_older_instance_backup(self):
        def edit(members, manifest):
            manifest["migrations"]["invoices"].remove(restore._EMAIL_LOG_MIGRATION)

        raw = tamper(self.raw, edit)
        wipe()
        restore_from(raw)
        self.assertEqual(snapshot(), self.original)

    def test_restore_keeps_unused_recovery_codes_and_does_not_revive_spent_ones(self):
        owner = self.world.owner
        spent, unused, *_ = mfa.issue_recovery_codes(owner)
        self.assertTrue(mfa.verify_mfa_code(owner, spent)[0])
        raw, _ = build()
        wipe()
        restore_from(raw)
        restored = User.objects.get(pk=owner.pk)
        self.assertFalse(mfa.verify_mfa_code(restored, spent)[0])
        self.assertTrue(mfa.verify_mfa_code(restored, unused)[0])
        self.assertFalse(mfa.verify_mfa_code(restored, unused)[0])

    def test_teams_and_grants_survive_whole_instance_restore(self):
        from zev import access
        from zev.models import Team, TeamAccessOffer, TeamMembership, ZevAccessGrant

        user = make_user("team_backup")
        team = Team.objects.create(name="Agency")
        offer = TeamAccessOffer.objects.create(
            team=team, zev=self.world.alpha, requested_by=user, role="manager", expires_on=self.world.alpha.start_date,
        )
        TeamMembership.objects.create(team=team, user=user, role="admin")
        ZevAccessGrant.objects.create(team=team, zev=self.world.alpha, role="manager")
        raw, _ = build()
        wipe()
        restore_from(raw)
        self.assertTrue(access.can_manage(User.objects.get(pk=user.pk), self.world.alpha))
        self.assertTrue(TeamAccessOffer.objects.filter(pk=offer.pk, requested_by=user).exists())

    def test_before_session_registry_restores_and_clears_current_logins(self):
        from accounts.jwt_utils import make_jwt_for_user
        from accounts.models import BrowserSession

        raw = tamper(self.raw, before_browser_sessions)
        make_jwt_for_user(User.objects.first())
        restore_from(raw, dry_run=True, force=True)
        self.assertTrue(BrowserSession.objects.exists())
        restore_from(raw, force=True)
        self.assertFalse(BrowserSession.objects.exists())
        self.assertEqual(snapshot(), self.original)

    def test_backup_from_before_sdat_restores_and_clears_live_routes(self):
        raw = tamper(self.raw, before_sdat_reception)
        mandate = create_sdat_mandate(self.world.alpha)
        restore_from(raw, dry_run=True, force=True)
        self.assertTrue(SdatRoute.objects.filter(pk=mandate.route_id).exists())
        restore_from(raw, force=True)
        self.assertFalse(SdatRoute.objects.exists())
        self.assertEqual(snapshot(), self.original)

    def test_a_fresh_instance_gets_every_row_back_exactly(self):
        wipe()
        self.assertEqual(User.objects.count(), 0)

        report = restore_from(self.raw)

        self.assertEqual(snapshot(), self.original)
        self.assertEqual(report.records, sum(len(rows) for rows in self.original.values()))

    def test_primary_keys_and_timestamps_are_preserved(self):
        wipe()
        restore_from(self.raw)
        alpha = Zev.objects.get(pk=self.world.alpha.pk)
        self.assertEqual(alpha.created_at, self.world.alpha.created_at)
        self.assertEqual(alpha.updated_at, self.world.alpha.updated_at)
        reading = MeterReading.objects.order_by("pk").first()
        original = next(r for r in self.original["metering.MeterReading"] if r["pk"] == reading.pk)
        self.assertEqual(reading.created_at, original["created_at"])

    def test_the_timestamp_flags_are_put_back(self):
        wipe()
        restore_from(self.raw)
        created = MeterReading._meta.get_field("created_at")
        updated = Zev._meta.get_field("updated_at")
        self.assertTrue(created.auto_now_add)
        self.assertTrue(updated.auto_now)
        # And they still work for ordinary writes.
        zev = Zev.objects.get(pk=self.world.alpha.pk)
        before = zev.updated_at
        zev.save()
        zev.refresh_from_db()
        self.assertGreater(zev.updated_at, before)

    def test_invoice_pdfs_come_back_under_the_same_name_and_bytes(self):
        wipe()
        for name in self.pdf_names:
            self.assertFalse(default_storage.exists(name))
        report = restore_from(self.raw)
        self.assertEqual(report.media_files, 2)
        invoice = Invoice.objects.get(pk=self.world.alpha_invoice.pk)
        self.assertEqual(invoice.pdf_file.name, self.alpha_pdf)
        with default_storage.open(invoice.pdf_file.name, "rb") as stored:
            self.assertEqual(stored.read(), PDF_BYTES)

    def test_ordinary_inserts_after_a_restore_do_not_collide(self):
        """The sequences moved: integer-keyed tables must accept the next row."""
        wipe()
        restore_from(self.raw)
        top_user = User.objects.order_by("-pk").first().pk
        top_rate = VatRate.objects.order_by("-pk").first().pk
        user = User.objects.create_user(username="after-restore", email="after@example.com", password="x" * 12)
        rate = VatRate.objects.create(rate=Decimal("0.0100"), valid_from=date(1998, 1, 1), valid_to=date(1998, 12, 31))
        self.assertGreater(user.pk, top_user)
        self.assertGreater(rate.pk, top_rate)

    def test_the_audit_trail_is_restored_and_the_restore_is_added_to_it(self):
        wipe()
        before = {r["pk"] for r in self.original["audit.AuditEvent"]}
        restore_from(self.raw)
        after = {e.pk: e for e in AuditEvent.objects.all()}
        self.assertTrue(before <= set(after))
        added = [e for pk, e in after.items() if pk not in before]
        self.assertEqual([e.action_type for e in added], [restore.ACTION_RESTORED])
        self.assertEqual(added[0].source, AuditEventSource.MANAGEMENT_COMMAND)
        self.assertEqual(added[0].metadata_json["forced"], False)

    def test_rows_that_outlived_a_deleted_community_are_restored(self):
        wipe()
        restore_from(self.raw)
        self.assertTrue(AuditEvent.objects.filter(zev__isnull=True, action_type="settings.updated").exists())
        self.assertEqual(
            len(snapshot()["invoices.ContractIssue"]),
            len(self.original["invoices.ContractIssue"]),
        )

    def test_a_bootstrap_superuser_does_not_make_the_instance_non_empty(self):
        wipe()
        User.objects.create_superuser(username="bootstrap", email="boot@example.com", password="first admin sentence")
        restore_from(self.raw)
        self.assertFalse(User.objects.filter(username="bootstrap").exists())
        self.assertEqual(snapshot()["accounts.User"], self.original["accounts.User"])

    def test_an_ozbk2_backup_restores_after_key_rotation(self):
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY]):
            sealed = io.BytesIO()
            crypto.encrypt_stream(io.BytesIO(self.raw), sealed)
        self.assertTrue(sealed.getvalue().startswith(b"OZBK2"))
        with override_settings(BACKUP_ENCRYPTION_KEYS=["N" * 40, KEY]):
            wipe()
            restore_from(sealed.getvalue())
        self.assertEqual(snapshot(), self.original)

    @override_settings(BACKUP_ENCRYPTION_KEYS=["N" * 40, KEY])
    def test_an_ozbk1_backup_verifies_and_restores_after_key_rotation(self):
        # Wrap a ZIP with today's schema in one original-format frame. The
        # synthetic KEY's v1 HKDF output and fingerprint were computed with
        # OpenSSL, independently of the application's derivation and writer.
        raw, manifest = build(fingerprint="063c3b3c94c509b1")
        key = bytes.fromhex("4f2be7c2d814a1523af13670e50f1a28a22483ee09331e8d60ed3d72ed326587")
        header = (
            b'{"algorithm": "AES-256-GCM", "chunk_size": 1048576, '
            b'"key_fingerprint": "063c3b3c94c509b1", "nonce_prefix": "01020304"}'
        )
        nonce = bytes.fromhex("01020304") + bytes(8)
        aad = hashlib.sha256(header).digest() + bytes(8) + b"\x01"
        frame = AESGCM(key).encrypt(nonce, raw, aad)
        legacy = b"OZBK1" + len(header).to_bytes(4, "big") + header + len(frame).to_bytes(4, "big") + frame

        verified = archive.verify_archive(io.BytesIO(legacy))
        self.assertEqual(verified["manifest"]["encryption"], manifest["encryption"])
        wipe()
        restore_from(legacy)
        self.assertEqual(snapshot(), self.original)

    @override_settings(BACKUP_ENCRYPTION_KEYS=[], BACKUP_REQUIRE_ENCRYPTION=True)
    def test_plain_backups_remain_readable_but_unknown_envelopes_never_fall_back_to_zip(self):
        self.assertEqual(archive.verify_archive(io.BytesIO(self.raw))["manifest"]["scope"], "instance")
        # ZIP allows prepended bytes, so passing this on as plaintext would succeed.
        with self.assertRaises(crypto.BackupEnvelopeError):
            restore_from(b"OZBK9" + self.raw, force=True)
        self.assertEqual(snapshot(), self.original)

    def test_an_encrypted_backup_without_its_key_is_refused_before_anything_changes(self):
        with override_settings(BACKUP_ENCRYPTION_KEYS=[KEY]):
            sealed = io.BytesIO()
            crypto.encrypt_stream(io.BytesIO(self.raw), sealed)
        with override_settings(BACKUP_ENCRYPTION_KEYS=[]), self.assertRaises(crypto.BackupCryptoError):
            restore_from(sealed.getvalue(), force=True)
        self.assertEqual(snapshot(), self.original)


class DryRunTests(RestoreTestCase):
    def test_dry_run_reads_everything_and_writes_nothing(self):
        wipe()
        report = restore_from(self.raw, dry_run=True)
        self.assertTrue(report.dry_run)
        self.assertEqual(report.records, sum(len(rows) for rows in self.original.values()))
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(Zev.objects.count(), 0)
        self.assertFalse(any(default_storage.exists(name) for name in self.pdf_names))
        self.assertFalse(AuditEvent.objects.exists())

    def test_dry_run_refuses_exactly_when_the_real_run_would(self):
        with self.assertRaises(restore.RestoreError):
            restore_from(self.raw, dry_run=True)

    def test_dry_run_with_force_reports_what_would_be_replaced(self):
        report = restore_from(self.raw, dry_run=True, force=True)
        self.assertEqual(report.replaced["zev.Zev"], 2)
        self.assertEqual(snapshot(), self.original)

    def test_dry_run_still_rejects_records_the_schema_cannot_hold(self):
        wipe()

        def edit(members, manifest):
            records = lines(members, "instance/app_settings.jsonl")
            records[0]["fields"]["a_column_that_does_not_exist"] = 1
            put_lines(members, "instance/app_settings.jsonl", records)

        with self.assertRaises(restore.RestoreError):
            restore_from(tamper(self.raw, edit), dry_run=True)


class RefusalTests(RestoreTestCase):
    def test_email_log_compatibility_is_one_way_and_does_not_skip_link_cleanup(self):
        def before_link_cleanup(members, manifest):
            manifest["migrations"]["invoices"].remove(restore._EMAIL_LOG_MIGRATION)
            manifest["migrations"]["invoices"].remove(restore._INVOICE_LINK_MIGRATION)

        raw = tamper(self.raw, before_link_cleanup)
        EmailLog.objects.create(invoice=self.world.alpha_invoice, recipient="a@example.com", subject="x" * 501)
        with self.assertRaisesMessage(restore.RestoreError, "separate installation") as error:
            restore_from(raw, dry_run=True, force=True)
        self.assertNotIn("migrate invoices", str(error.exception))

        applied = restore.MigrationRecorder(connection).applied_migrations()
        del applied[("invoices", restore._EMAIL_LOG_MIGRATION)]
        with (
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=applied),
            self.assertRaisesMessage(restore.RestoreError, "has not applied migrations"),
        ):
            restore_from(self.raw, dry_run=True, force=True)

    def test_parallel_accounts_migration_cannot_suggest_reversing_recovery_code_storage(self):
        applied = restore.MigrationRecorder(connection).applied_migrations()
        # Both recovery migrations are in the backup. Only the target has
        # a sibling sorting between 0032 and 0035_recovery_code_slots.
        extra = {**applied, ("accounts", "0033_parallel_change"): mock.sentinel.sibling}
        with (
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=extra),
            self.assertRaisesMessage(restore.RestoreError, "remove MFA recovery code storage") as error,
        ):
            restore_from(self.raw, dry_run=True, force=True)
        self.assertNotIn("manage.py migrate", str(error.exception))
        self.assertEqual(snapshot(), self.original)

    def test_pre_upgrade_archive_requires_matching_release_even_on_a_downgraded_target(self):
        def before_recovery_upgrade(members, manifest):
            for name in ("0035_recovery_code_slots", "0036_wrap_recovery_codes"):
                manifest["migrations"]["accounts"].remove(name)

        raw = tamper(self.raw, before_recovery_upgrade)
        with self.assertRaisesMessage(restore.RestoreError, "MFA recovery code upgrade") as error:
            restore_from(raw, force=True)
        self.assertNotIn("manage.py migrate", str(error.exception))
        self.assertEqual(snapshot(), self.original)
        wipe()
        migrations = restore.MigrationRecorder(connection).applied_migrations()
        old = {key: value for key, value in migrations.items() if key[1] not in restore._RECOVERY_MIGRATIONS}
        with (
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=old),
            self.assertRaisesMessage(restore.RestoreError, "separate installation"),
        ):
            restore_from(raw, dry_run=True)

    def test_session_table_required_even_when_absent_from_backup(self):
        applied = restore.MigrationRecorder(connection).applied_migrations()
        without = {key: value for key, value in applied.items() if key[1] != restore._SESSION_MIGRATION}
        with (
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=without),
            self.assertRaisesMessage(restore.RestoreError, "python manage.py migrate"),
        ):
            restore_from(tamper(self.raw, before_browser_sessions), dry_run=True, force=True)

        def older(members, manifest):
            before_browser_sessions(members, manifest)
            manifest["migrations"]["accounts"].remove("0037_protect_login_credentials")

        with self.assertRaisesMessage(restore.RestoreError, "separate installation"):
            restore_from(tamper(self.raw, older), force=True)
        self.assertEqual(snapshot(), self.original)

    def test_dry_run_requires_sdat_tables_even_for_an_old_backup(self):
        applied = restore.MigrationRecorder(connection).applied_migrations()
        without = {key: value for key, value in applied.items() if key[1] != restore._SDAT_MIGRATION}
        with (
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=without),
            self.assertRaisesMessage(restore.RestoreError, "python manage.py migrate"),
        ):
            restore_from(tamper(self.raw, before_sdat_reception), dry_run=True, force=True)

    def test_old_backup_cannot_require_rolling_back_inbox_or_grid_dependencies(self):
        def drop(app, *names):
            def edit(members, manifest):
                before_sdat_reception(members, manifest)
                for name in names:
                    manifest["migrations"][app].remove(name)
            return tamper(self.raw, edit)

        for app, name in (("metering", "0013_production_forecast"), ("zev", "0048_production_forecast")):
            with self.subTest(app=app), self.assertRaisesMessage(restore.RestoreError, "separate installation") as error:
                restore_from(drop(app, name), force=True)
            self.assertNotIn("manage.py migrate", str(error.exception))
        self.assertEqual(snapshot(), self.original)
        # Even an archive claiming the credential migrations must include
        # their prerequisites. Rolling back teams would undo link protection.
        with self.assertRaises(restore.RestoreError) as error:
            restore_from(drop("zev", "0052_access_teams"), force=True)
        self.assertIn("stored credential protection", str(error.exception))
        self.assertNotIn("manage.py migrate", str(error.exception))
        self.assertNotIn("SDAT", str(error.exception))
        # A later, independent migration still has the ordinary recovery path.
        with self.assertRaisesMessage(restore.RestoreError, "migrate tariffs 0026_fixed_share_local"):
            restore_from(drop("tariffs", "0027_local_price_cap"), force=True)

    def test_a_populated_instance_is_refused_without_force_and_left_alone(self):
        with self.assertRaisesMessage(restore.RestoreError, "--force"):
            restore_from(self.raw)
        self.assertEqual(snapshot(), self.original)

    def test_force_replaces_the_instance_with_the_backup(self):
        Zev.objects.filter(pk=self.world.alpha.pk).update(name="Renamed after the backup")
        create_managed_zev(name="Not in the backup", owner=self.world.owner)
        User.objects.create_user(username="intruder", email="intruder@example.com", password="x" * 12)
        AuditEvent.objects.filter(action_type="invoice.sent").delete()

        report = restore_from(self.raw, force=True)

        self.assertEqual(snapshot()["zev.Zev"], self.original["zev.Zev"])
        self.assertEqual(snapshot()["accounts.User"], self.original["accounts.User"])
        self.assertTrue(AuditEvent.objects.filter(action_type="invoice.sent").exists())
        self.assertGreater(sum(report.replaced.values()), 0)
        restored = AuditEvent.objects.get(action_type=restore.ACTION_RESTORED)
        self.assertTrue(restored.metadata_json["forced"])

    def test_force_survives_rows_outside_the_backup_that_point_at_it(self):
        """An export job protects its community, a token cascades from its user."""
        from accounts.models import EmailVerificationToken

        ExportJob.objects.create(zev=self.world.alpha, requester=self.world.owner)
        EmailVerificationToken.objects.create(user=self.world.owner, token="t" * 64)
        restore_from(self.raw, force=True)
        self.assertEqual(snapshot()["zev.Zev"], self.original["zev.Zev"])

    def test_a_transfer_archive_is_refused_by_name(self):
        buffer = io.BytesIO()
        build_transfer_archive(self.world.alpha, None, buffer)
        wipe()
        with self.assertRaisesMessage(archive.ArchiveError, "not a backup"):
            restore_from(buffer.getvalue())
        self.assertEqual(Zev.objects.count(), 0)

    def test_a_single_community_backup_is_refused(self):
        raw, _ = build(scope="zev", zev=self.world.alpha)
        wipe()
        with self.assertRaisesMessage(restore.RestoreError, "single community"):
            restore_from(raw)
        self.assertEqual(Zev.objects.count(), 0)

    def test_a_backup_from_a_newer_version_is_refused(self):
        def edit(members, manifest):
            manifest["migrations"]["zev"].append("9999_from_the_future")

        wipe()
        with self.assertRaisesMessage(restore.RestoreError, "newer version"):
            restore_from(tamper(self.raw, edit))
        self.assertEqual(Zev.objects.count(), 0)

    def test_a_database_that_has_not_applied_the_backups_migrations_is_told_to_migrate(self):
        recorder = restore.MigrationRecorder(connection).applied_migrations()
        missing = next(key for key in recorder if key[0] == "zev")
        without = {key: value for key, value in recorder.items() if key != missing}
        wipe()
        with (
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=without),
            self.assertRaisesMessage(restore.RestoreError, "migrate"),
        ):
            restore_from(self.raw)
        with (
            override_settings(OPENZEV_COMPOSE_DB=True),
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=without),
            self.assertRaisesMessage(restore.RestoreError, "docker compose up -d migrate"),
        ):
            restore_from(self.raw)

    def test_credential_upgrade_never_suggests_downgrading_for_an_old_backup(self):
        for app, name in restore._CREDENTIAL_MIGRATIONS.items():
            def edit(members, manifest):
                manifest["migrations"][app].remove(name)

            with self.subTest(app=app), self.assertRaises(restore.RestoreError) as caught:
                restore_from(tamper(self.raw, edit), force=True)
            self.assertIn("separate installation", str(caught.exception))
            self.assertNotIn("manage.py migrate", str(caught.exception))
            self.assertEqual(snapshot(), self.original)

    def test_newer_compose_schema_requires_an_isolated_restore(self):
        applied = restore.MigrationRecorder(connection).applied_migrations()
        newer = {**applied, ("zev", "9999_future"): None}
        with (
            override_settings(OPENZEV_COMPOSE_DB=True),
            mock.patch.object(restore.MigrationRecorder, "applied_migrations", return_value=newer),
            self.assertRaisesMessage(restore.RestoreError, "isolated volumes") as caught,
        ):
            restore_from(self.raw, force=True)
        self.assertNotIn("manage.py migrate", str(caught.exception))
        self.assertEqual(snapshot(), self.original)

    def test_unrelated_apps_migrating_does_not_block_a_restore(self):
        def edit(members, manifest):
            manifest["migrations"]["django_celery_beat"] = []

        wipe()
        restore_from(tamper(self.raw, edit))
        self.assertEqual(snapshot(), self.original)


class IntegrityTests(RestoreTestCase):
    def test_a_corrupted_member_is_refused_before_anything_changes(self):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as zf:
            members = {n: zf.read(n) for n in zf.namelist()}
        target = next(n for n in members if n.endswith("accounts.jsonl"))
        members[target] = members[target].replace(b"bk_admin", b"bk_evil!")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zf:
            for name, data in members.items():
                zf.writestr(name, data)
        with self.assertRaises(archive.ArchiveError):
            restore_from(out.getvalue(), force=True)
        self.assertEqual(snapshot(), self.original)

    def test_a_backup_missing_a_whole_section_is_refused(self):
        def edit(members, manifest):
            del members["instance/accounts.jsonl"]
            manifest["counts"].pop("instance/accounts", None)

        wipe()
        with self.assertRaises(archive.ArchiveError) as caught:
            restore_from(tamper(self.raw, edit))
        self.assertIn("instance/accounts.jsonl", "\n".join(caught.exception.failures))
        self.assertEqual(User.objects.count(), 0)

    def test_a_section_cannot_create_rows_of_a_model_it_does_not_own(self):
        def edit(members, manifest):
            records = lines(members, "instance/accounts.jsonl")
            records.append({"model": "sessions.session", "pk": "abc", "fields": {"session_data": "x", "expire_date": "2030-01-01T00:00:00Z"}})
            put_lines(members, "instance/accounts.jsonl", records)

        wipe()
        with self.assertRaisesMessage(restore.RestoreError, "does not belong"):
            restore_from(tamper(self.raw, edit))
        self.assertEqual(User.objects.count(), 0)

    def test_a_record_the_schema_cannot_read_is_reported_without_quoting_its_content(self):
        def edit(members, manifest):
            name = f"zevs/{self.world.alpha.pk}/participants.jsonl"
            records = lines(members, name)
            records[0]["fields"]["not_a_column"] = "Secret Personal Name"
            put_lines(members, name, records)

        wipe()
        with self.assertLogs(restore.logger, "ERROR") as logs, self.assertRaises(restore.RestoreError) as caught:
            restore_from(tamper(self.raw, edit))
        self.assertEqual([record.msg for record in logs.records], [Event.RESTORE_READ_FAILED])
        self.assertIn("participants.jsonl", str(caught.exception))
        self.assertNotIn("Secret Personal Name", str(caught.exception))
        self.assertEqual(Zev.objects.count(), 0)

    def test_rows_pointing_at_rows_the_backup_lacks_roll_everything_back(self):
        def edit(members, manifest):
            name = f"zevs/{self.world.alpha.pk}/invoices.jsonl"
            records = lines(members, name)
            invoice = next(r for r in records if r["model"] == "invoices.invoice")
            invoice["fields"]["participant"] = str(uuid.uuid4())
            put_lines(members, name, records)

        wipe()
        with self.assertRaises(restore.RestoreError):
            restore_from(tamper(self.raw, edit))
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(Zev.objects.count(), 0)
        self.assertFalse(any(default_storage.exists(n) for n in self.pdf_names))


class RollbackTests(RestoreTestCase):
    def test_a_failure_after_the_media_step_undoes_the_rows_and_the_files(self):
        wipe()
        with (
            mock.patch.object(restore, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(Zev.objects.count(), 0)
        self.assertFalse(any(default_storage.exists(n) for n in self.pdf_names))

    def test_a_pdf_the_restore_overwrote_is_put_back_when_it_fails(self):
        name = self.alpha_pdf
        default_storage.delete(name)
        default_storage.save(name, io.BytesIO(b"the pdf as it is now"))
        with (
            mock.patch.object(restore, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw, force=True)
        with default_storage.open(name, "rb") as stored:
            self.assertEqual(stored.read(), b"the pdf as it is now")

    def test_a_failed_forced_restore_leaves_the_existing_data_in_place(self):
        Zev.objects.filter(pk=self.world.beta.pk).update(name="Edited after the backup")
        edited = snapshot()
        with (
            mock.patch.object(restore, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw, force=True)
        self.assertEqual(snapshot(), edited)

    def test_the_timestamp_flags_come_back_even_when_the_load_fails(self):
        wipe()
        with (
            mock.patch.object(restore, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw)
        self.assertTrue(MeterReading._meta.get_field("created_at").auto_now_add)

    def test_an_audit_failure_does_not_undo_a_finished_restore(self):
        wipe()
        with mock.patch("audit.services.record_audit_event", side_effect=RuntimeError("audit down")):
            restore_from(self.raw)
        self.assertEqual(snapshot(), self.original)


class MediaTests(RestoreTestCase):
    def test_a_file_already_at_that_name_is_replaced_not_renamed(self):
        name = self.alpha_pdf
        default_storage.delete(name)
        default_storage.save(name, io.BytesIO(b"stale bytes"))
        restore_from(self.raw, force=True)
        self.assertEqual(Invoice.objects.get(pk=self.world.alpha_invoice.pk).pdf_file.name, name)
        with default_storage.open(name, "rb") as stored:
            self.assertEqual(stored.read(), PDF_BYTES)

    def test_a_pdf_that_was_missing_when_the_backup_was_taken_is_reported(self):
        default_storage.delete(self.beta_pdf)
        raw, manifest = build()
        wipe()
        report = restore_from(raw)
        self.assertEqual(report.media_missing, 1)
        self.assertEqual(report.media_files, 1)

    def test_media_the_database_does_not_reference_is_not_written(self):
        alpha = str(self.world.alpha.pk)

        def edit(members, manifest):
            members[f"zevs/{alpha}/media/planted.txt"] = b"not an invoice"
            members[f"zevs/{alpha}/media/../../escape.txt"] = b"path traversal"

        wipe()
        report = restore_from(tamper(self.raw, edit))
        self.assertEqual(report.media_skipped, 2)
        self.assertFalse(default_storage.exists("planted.txt"))
        self.assertFalse((Path(settings.MEDIA_ROOT).parent / "escape.txt").exists())


MFA_KEY = Fernet.generate_key().decode()
OTHER_MFA_KEY = Fernet.generate_key().decode()
TOTP_SECRET = "JBSWY3DPEHPK3PXP"


def add_authenticator(user, key):
    device = TotpDevice(user=user)
    with override_settings(MFA_ENCRYPTION_KEYS=[key]):
        device.set_secret(TOTP_SECRET)
    device.save()


class MfaKeyWarningTests(TestCase):
    def warnings_for(self, *, backup_keys, restore_keys):
        with override_settings(MFA_ENCRYPTION_KEYS=backup_keys):
            raw, _ = build()
        with override_settings(MFA_ENCRYPTION_KEYS=restore_keys):
            return restore_from(raw, dry_run=True, force=True).warnings

    def test_no_authenticators_means_nothing_to_warn_about(self):
        self.assertEqual(self.warnings_for(backup_keys=[MFA_KEY], restore_keys=[]), [])

    def test_readable_secrets_are_silent_even_with_an_unrelated_fingerprint(self):
        add_authenticator(make_user("member"), MFA_KEY)
        self.assertEqual(self.warnings_for(backup_keys=[OTHER_MFA_KEY], restore_keys=[MFA_KEY]), [])

    def test_partial_key_rotation_warns_once_with_the_number_affected(self):
        add_authenticator(make_user("first"), MFA_KEY)
        add_authenticator(make_user("second"), OTHER_MFA_KEY)
        add_authenticator(make_user("third"), OTHER_MFA_KEY)
        warnings = self.warnings_for(backup_keys=[MFA_KEY, OTHER_MFA_KEY], restore_keys=[MFA_KEY])
        self.assertEqual(len(warnings), 1)
        self.assertIn("2 of 3 authenticator", warnings[0])
        self.assertIn("recovery code", warnings[0])

    def test_an_unset_key_is_named(self):
        add_authenticator(make_user("member"), MFA_KEY)
        warnings = self.warnings_for(backup_keys=[], restore_keys=[])
        self.assertEqual(len(warnings), 1)
        self.assertIn("MFA_ENCRYPTION_KEYS (not set)", warnings[0])

    def test_a_malformed_key_warns_instead_of_failing(self):
        add_authenticator(make_user("member"), MFA_KEY)
        warnings = self.warnings_for(backup_keys=[MFA_KEY], restore_keys=[MFA_KEY, "M" * 44])
        self.assertEqual(len(warnings), 1)
        self.assertIn("1 of 1 authenticator", warnings[0])
        self.assertNotIn("not set", warnings[0])


class SourceUrlTests(SimpleTestCase):
    def test_bucket_and_key_are_split(self):
        self.assertEqual(storage.parse_s3_url("s3://bkt/some/prefix/a.zip.enc"), ("bkt", "some/prefix/a.zip.enc"))

    def test_anything_else_is_refused(self):
        for bad in ("s3://bucket", "s3:///key", "https://example.com/a", "bucket/key"):
            with self.subTest(bad), self.assertRaises(storage.DestinationError):
                storage.parse_s3_url(bad)

    @override_settings(BACKUP_S3_ACCESS_KEY_ID="", BACKUP_S3_SECRET_ACCESS_KEY="")
    def test_download_uses_the_endpoint_and_default_credentials_when_no_keys_are_set(self):
        client = mock.Mock()
        with mock.patch.object(storage, "s3_client", return_value=client) as make:
            storage.fetch_archive("s3://bkt/a/b.zip", "/tmp/x", endpoint_url="https://minio.test", region="eu-1")
        source = make.call_args.args[0]
        self.assertEqual((source.endpoint_url, source.region, source.credential_mode), ("https://minio.test", "eu-1", "default"))
        self.assertEqual(client.download_file.call_args.args[:2], ("bkt", "a/b.zip"))

    @override_settings(BACKUP_S3_ACCESS_KEY_ID="AK", BACKUP_S3_SECRET_ACCESS_KEY="SK")
    def test_download_uses_environment_credentials_when_both_are_set(self):
        with mock.patch.object(storage, "s3_client", return_value=mock.Mock()) as make:
            storage.fetch_archive("s3://bkt/k", "/tmp/x")
        self.assertEqual(make.call_args.args[0].credential_mode, "environment")

    def test_a_provider_error_becomes_a_safe_message(self):
        from botocore.exceptions import ClientError

        error = ClientError({"Error": {"Code": "NoSuchKey", "Message": "secret-bucket-detail"}}, "GetObject")
        client = mock.Mock()
        client.download_file.side_effect = error
        with (
            mock.patch.object(storage, "s3_client", return_value=client),
            self.assertRaises(storage.DestinationError) as caught,
        ):
            storage.fetch_archive("s3://bkt/k", "/tmp/x")
        self.assertNotIn("secret-bucket-detail", str(caught.exception))


class CommandTests(RestoreTestCase):
    def setUp(self):
        super().setUp()
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def backup_file(self, raw=None) -> Path:
        path = self.tmp / "backup.zip"
        path.write_bytes(self.raw if raw is None else raw)
        return path

    def run_command(self, source, *extra):
        out, err = StringIO(), StringIO()
        call_command("openzev_restore", "--mode", "instance", "--from", str(source), *extra, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_restores_from_a_file_and_prints_a_summary(self):
        wipe()
        out, _ = self.run_command(self.backup_file())
        self.assertIn("Restore complete.", out)
        self.assertIn("fresh SECRET_KEY and JWT_SIGNING_KEY", out)
        self.assertIn("zev.Zev", out)
        self.assertIn(f"version       {self.manifest['openzev_version']}", out)
        self.assertEqual(snapshot()["zev.Zev"], self.original["zev.Zev"])

    def test_dry_run_says_it_changed_nothing(self):
        wipe()
        out, _ = self.run_command(self.backup_file(), "--dry-run")
        self.assertIn("nothing was changed", out)
        self.assertNotIn("JWT_SIGNING_KEY", out)
        self.assertEqual(Zev.objects.count(), 0)

    def test_a_forced_restore_names_what_it_replaced(self):
        out, _ = self.run_command(self.backup_file(), "--force")
        self.assertIn("existing rows (", out)
        self.assertIn("zev.Zev 2", out)

    def test_refusal_is_a_command_error_with_the_reason(self):
        with self.assertRaisesMessage(CommandError, "--force"):
            self.run_command(self.backup_file())

    def test_a_missing_file_is_a_command_error(self):
        with self.assertRaisesMessage(CommandError, "Cannot read"):
            self.run_command("/nonexistent/backup.zip")

    def test_verification_failures_are_listed_on_stderr(self):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as zf:
            members = {name: zf.read(name) for name in zf.namelist()}
        members["stowaway.txt"] = b"not vouched for by the manifest"
        rebuilt = io.BytesIO()
        with zipfile.ZipFile(rebuilt, "w") as zf:
            for name, data in members.items():
                zf.writestr(name, data)
        err = StringIO()
        with self.assertRaises(CommandError):
            call_command(
                "openzev_restore", "--mode", "instance", "--from", str(self.backup_file(rebuilt.getvalue())),
                "--force", stdout=StringIO(), stderr=err,
            )
        self.assertIn("stowaway.txt", err.getvalue())

    def test_an_s3_source_is_downloaded_then_restored(self):
        wipe()

        def fake_fetch(url, target, *, endpoint_url="", region=""):
            self.assertEqual((url, endpoint_url, region), ("s3://bkt/openzev/b.zip", "https://minio.test", "eu-1"))
            target.write_bytes(self.raw)

        with mock.patch("backups.management.commands.openzev_restore.fetch_archive", side_effect=fake_fetch):
            out, _ = self.run_command(
                "s3://bkt/openzev/b.zip", "--endpoint-url", "https://minio.test", "--region", "eu-1"
            )
        self.assertIn("Restore complete.", out)
        self.assertEqual(snapshot()["zev.Zev"], self.original["zev.Zev"])

    def test_an_s3_failure_is_a_command_error_with_the_safe_message(self):
        with (
            mock.patch(
                "backups.management.commands.openzev_restore.fetch_archive",
                side_effect=storage.DestinationError("Could not reach the storage endpoint."),
            ),
            self.assertRaisesMessage(CommandError, "Could not reach"),
        ):
            self.run_command("s3://bkt/k")

    def test_an_integration_key_mismatch_is_printed_on_stderr(self):
        with override_settings(INTEGRATION_ENCRYPTION_KEYS=[SUPPLEMENTARY_KEY]):
            raw, _ = build()
        with override_settings(INTEGRATION_ENCRYPTION_KEYS=["O" * 44]):
            _, err = self.run_command(self.backup_file(raw), "--dry-run", "--force")
        self.assertIn("WARNING: This backup holds 1 energy data source", err)

    def test_a_worker_backup_warns_on_stderr_and_the_original_key_still_works_afterwards(self):
        add_authenticator(self.world.member, MFA_KEY)
        with override_settings(MFA_ENCRYPTION_KEYS=[]):
            raw, manifest = build()
        self.assertEqual(manifest["secret_fingerprints"]["mfa_encryption_keys"], [])
        source = self.backup_file(raw)
        private = (MFA_KEY, OTHER_MFA_KEY, TOTP_SECRET, self.world.member.username)
        wipe()
        with override_settings(MFA_ENCRYPTION_KEYS=[OTHER_MFA_KEY]), self.assertNoLogs(restore.logger):
            for options in [("--dry-run",), ()]:
                with self.subTest(options=options):
                    out, err = self.run_command(source, *options)
                    self.assertEqual(err.count("WARNING:"), 1)
                    self.assertIn("1 of 1 authenticator", err)
                    self.assertFalse(any(value in out + err for value in private))
        with override_settings(MFA_ENCRYPTION_KEYS=[MFA_KEY]):
            self.assertEqual(TotpDevice.objects.get().secret, TOTP_SECRET)


class SequenceTests(RestoreTestCase):
    """The reset itself is a PostgreSQL statement (``setval``); SQLite needs none.

    What can be checked everywhere is *which* tables are handed to the database:
    every integer-keyed backed-up model, and none of the UUID-keyed ones. The
    statement's effect was verified against a real PostgreSQL restore (see the
    spec's verification notes).
    """

    def test_every_integer_keyed_model_is_reset_and_no_other(self):
        wipe()
        with mock.patch.object(restore.connection.ops, "sequence_reset_sql", return_value=[]) as reset:
            restore_from(self.raw)
        models = reset.call_args.args[1]
        expected = {
            apps.get_model(label)
            for label in backed_up_labels()
            if apps.get_model(label)._meta.pk.get_internal_type() in {"AutoField", "BigAutoField", "SmallAutoField"}
        }
        self.assertEqual(set(models), expected)
        self.assertIn(User, models)
        self.assertIn(VatRate, models)
        self.assertNotIn(Zev, models)
