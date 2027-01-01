"""Restoring one community into a running instance.

The promises worth testing are the negative ones: nothing outside the target
community changes — not another community or an audit event; newly restored
managing access protects its account — and a refusal or a failure leaves the community exactly as it was.
"""

import io
import json
from decimal import Decimal
from unittest import mock

from django.apps import apps
from django.core.files.storage import default_storage
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User, UserRole
from analytics.models import AnalyticsToken
from audit.models import AuditEvent
from backups import restore, restore_zev
from backups.fixtures import PDF_BYTES, build_world
from backups.models import BackupJobStatus, RestoreJob
from backups.registry import ZEV_SECTIONS
from backups.test_archive import build
from backups.test_restore_instance import (
    before_sdat_reception, create_sdat_mandate, lines, plain_value, put_lines, snapshot, tamper,
)
from exports.models import ExportJob
from invoices.models import BankTransaction, ContractIssue, Credit, EmailLog, Invoice, InvoiceStatus
from metering.models import MeterReading
from testing.helpers import make_user
from zev.models import MeteringPoint, Participant, Zev, ZevAccessGrant


def zev_rows(zev_id) -> dict[str, list[dict]]:
    """The community's restorable rows, field for field (kept sections — the audit
    trail and access grants — are not restored)."""
    result = {}
    for name, parts in ZEV_SECTIONS:
        if name in restore_zev._KEPT_SECTIONS:
            continue
        for part in parts:
            model = apps.get_model(part.label)
            fields = [f.name for f in model._meta.concrete_fields if f.serialize]
            rows = [
                {"pk": obj.pk, **{n: plain_value(getattr(obj, model._meta.get_field(n).attname)) for n in fields}}
                for obj in model._base_manager.filter(**{part.lookup: zev_id}).order_by("pk")
            ]
            result[part.label] = rows
    return result


def rows_outside(zev_id) -> dict[str, list[dict]]:
    """Every backed-up row that does not belong to ``zev_id``: must be identical after a restore."""
    everything = snapshot()
    mine = zev_rows(zev_id)
    outside = {}
    for label, rows in everything.items():
        own = {row["pk"] for row in mine.get(label, [])}
        outside[label] = [row for row in rows if row["pk"] not in own]
    return outside


def restore_from(raw: bytes, zev_id, **options):
    return restore_zev.restore_zev(io.BytesIO(raw), str(zev_id), **options)


class ZevRestoreTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.world = build_world()
        cls.alpha_id = cls.world.alpha.pk
        cls.beta_id = cls.world.beta.pk
        cls.raw, cls.manifest = build()
        cls.original_alpha = zev_rows(cls.alpha_id)
        cls.alpha_pdf = cls.world.alpha_invoice.pdf_file.name

    def setUp(self):
        self.addCleanup(self._put_pdf_back)

    def _put_pdf_back(self):
        default_storage.delete(self.alpha_pdf)
        default_storage.save(self.alpha_pdf, io.BytesIO(PDF_BYTES))

    def damage_alpha(self):
        """Change alpha the way a bad week might: rename it, lose people and readings, add an invoice."""
        Zev.objects.filter(pk=self.alpha_id).update(name="Damaged")
        # A credited invoice is protected, so the credit notes go first.
        Credit.objects.filter(zev_id=self.alpha_id).delete()
        Invoice.objects.filter(zev_id=self.alpha_id, participant__party__first_name="Alice").delete()
        Participant.objects.filter(zev_id=self.alpha_id, party__first_name="Alice").delete()
        MeterReading.objects.filter(metering_point__zev_id=self.alpha_id).delete()


class ReplaceInPlaceTests(ZevRestoreTestCase):
    def test_older_backup_does_not_recommend_rerunning_invoice_link_cleanup_for_other_communities(self):
        def edit(members, manifest):
            manifest["migrations"]["invoices"].remove(restore._EMAIL_LOG_MIGRATION)
            manifest["migrations"]["invoices"].remove(restore._INVOICE_LINK_MIGRATION)

        raw = tamper(self.raw, edit)
        before = rows_outside(self.alpha_id)
        for dry_run in (True, False):
            with self.assertRaisesMessage(restore.RestoreError, "separate installation") as caught:
                restore_from(raw, self.alpha_id, dry_run=dry_run, force=True)
            self.assertNotIn("manage.py migrate", str(caught.exception))
            self.assertIn("matching accounts and price sources", str(caught.exception))
        self.assertEqual(rows_outside(self.alpha_id), before)

    def test_restore_cannot_reactivate_mfa_issued_analytics_tokens_after_reset(self):
        def issue(zev, prefix):
            return AnalyticsToken.objects.create(
                name="Dashboard", zev=zev, created_by=self.world.owner, issued_with_mfa=True,
                prefix=prefix, hashed_key="0" * 64,
            )

        token = issue(self.world.alpha, "alpha")
        other = issue(self.world.beta, "beta")
        raw, _ = build()
        token.revoked_at = timezone.now()
        token.save(update_fields=["revoked_at"])
        restore_from(raw, self.alpha_id)
        token.refresh_from_db()
        other.refresh_from_db()
        self.assertTrue(token.is_revoked)
        self.assertTrue(other.is_active)

    def test_older_email_logs_restore_without_narrowing_another_communitys_subjects(self):
        def old_log_schema(members, manifest):
            manifest["migrations"]["invoices"].remove(restore._EMAIL_LOG_MIGRATION)

        raw = tamper(self.raw, old_log_schema)
        other = EmailLog.objects.create(
            invoice=Invoice.objects.get(zev_id=self.beta_id), recipient="other@example.com",
            subject="x" * 501, status=EmailLog.Status.SENT,
        )
        self.damage_alpha()
        restore_from(raw, self.alpha_id, dry_run=True)
        restore_from(raw, self.alpha_id)
        self.assertEqual(zev_rows(self.alpha_id), self.original_alpha)
        other.refresh_from_db()
        self.assertEqual(other.subject, "x" * 501)

    def test_missing_link_key_prevents_preview_and_replacement(self):
        self.damage_alpha()
        before = zev_rows(self.alpha_id)
        for dry_run in (True, False):
            with self.settings(CREDENTIAL_ENCRYPTION_KEYS=[]), self.assertRaisesMessage(
                restore.RestoreError, "CREDENTIAL_ENCRYPTION_KEYS",
            ):
                restore_from(self.raw, self.alpha_id, dry_run=dry_run, force=True)
            self.assertEqual(zev_rows(self.alpha_id), before)

        restore_from(self.raw, self.alpha_id)
        self.assertEqual(self.world.alpha_invoice.access_tokens.get().secret, "s" * 32)

    def test_backup_from_before_sdat_restores_and_invalidates_live_authority(self):
        raw = tamper(self.raw, before_sdat_reception)
        mandate = create_sdat_mandate(self.world.alpha)
        self.damage_alpha()
        restore_from(raw, self.alpha_id, dry_run=True)
        mandate.refresh_from_db()
        self.assertIsNone(mandate.revoked_at)
        restore_from(raw, self.alpha_id)
        self.assertEqual(zev_rows(self.alpha_id), self.original_alpha)
        mandate.refresh_from_db()
        self.assertIsNotNone(mandate.revoked_at)
        self.assertIsNone(mandate.route.revoked_at)

    def test_a_damaged_community_comes_back_exactly(self):
        self.damage_alpha()
        result = restore_from(self.raw, self.alpha_id)
        self.assertEqual(zev_rows(self.alpha_id), self.original_alpha)
        self.assertFalse(result.plan["blocked"])
        self.assertGreater(result.plan["restored"]["metering.MeterReading"], 0)

    def test_nothing_outside_the_community_changes(self):
        before = rows_outside(self.alpha_id)
        self.damage_alpha()
        damaged_outside = rows_outside(self.alpha_id)
        restore_from(self.raw, self.alpha_id)
        self.assertEqual(rows_outside(self.alpha_id), damaged_outside)
        # ...and the damage really was confined to alpha, so the comparison means something.
        self.assertEqual(damaged_outside["zev.Zev"], before["zev.Zev"])

    def test_no_account_row_is_created_modified_or_deleted(self):
        accounts = snapshot()["accounts.User"]
        self.damage_alpha()
        restore_from(self.raw, self.alpha_id)
        self.assertEqual(snapshot()["accounts.User"], accounts)

    def test_the_community_row_is_updated_in_place_so_links_to_it_survive(self):
        """Deleting it would null the audit events' community and the owner's preferred one."""
        events = list(AuditEvent.objects.filter(zev_id=self.alpha_id).values_list("pk", flat=True))
        self.assertTrue(events)
        self.damage_alpha()
        restore_from(self.raw, self.alpha_id)
        self.assertEqual(
            set(AuditEvent.objects.filter(zev_id=self.alpha_id).values_list("pk", flat=True)), set(events)
        )
        self.world.owner.refresh_from_db()
        self.assertEqual(self.world.owner.preferred_zev_id, self.alpha_id)

    def test_the_audit_trail_is_untouched_and_the_restore_writes_none_of_its_own(self):
        trail = snapshot()["audit.AuditEvent"]
        self.damage_alpha()
        restore_from(self.raw, self.alpha_id)
        self.assertEqual(snapshot()["audit.AuditEvent"], trail)

    def test_a_deleted_community_is_recreated_and_its_old_audit_events_stay_as_they_were(self):
        Credit.objects.filter(zev_id=self.alpha_id).delete()
        Invoice.objects.filter(zev_id=self.alpha_id).delete()
        Zev.objects.filter(pk=self.alpha_id).delete()
        orphaned = snapshot()["audit.AuditEvent"]
        self.assertFalse(Zev.objects.filter(pk=self.alpha_id).exists())

        result = restore_from(self.raw, self.alpha_id)

        self.assertFalse(result.plan["zev"]["exists_now"])
        self.assertEqual(zev_rows(self.alpha_id), self.original_alpha)
        self.assertEqual(snapshot()["audit.AuditEvent"], orphaned)

    def test_other_communities_can_be_restored_from_the_same_instance_backup(self):
        Zev.objects.filter(pk=self.beta_id).update(name="Damaged beta")
        restore_from(self.raw, self.beta_id)
        self.assertEqual(Zev.objects.get(pk=self.beta_id).name, "Beta")
        self.assertEqual(Zev.objects.get(pk=self.alpha_id).name, "Alpha")

    def test_a_single_community_backup_restores_that_community(self):
        raw, _ = build("zev", self.world.alpha)
        self.damage_alpha()
        restore_from(raw, self.alpha_id)
        self.assertEqual(zev_rows(self.alpha_id), self.original_alpha)

    def test_a_community_the_backup_does_not_hold_is_refused(self):
        raw, _ = build("zev", self.world.alpha)
        with self.assertRaisesMessage(restore.RestoreError, "does not contain that community"):
            restore_from(raw, self.beta_id)

    def test_invoice_pdfs_are_written_back_under_their_names(self):
        default_storage.delete(self.alpha_pdf)
        restore_from(self.raw, self.alpha_id)
        with default_storage.open(self.alpha_pdf, "rb") as stored:
            self.assertEqual(stored.read(), PDF_BYTES)

    def test_a_sequence_only_advances_for_integer_keys(self):
        with mock.patch.object(restore.connection.ops, "sequence_reset_sql", return_value=[]) as reset:
            restore_from(self.raw, self.alpha_id)
        models = reset.call_args.args[1]
        self.assertEqual(
            {m._meta.label for m in models},
            {"invoices.InvoiceDynamicSourceEvidence", "invoices.Charge_participants"},
        )


class LockTests(ZevRestoreTestCase):
    def test_the_community_row_is_locked_for_the_duration_of_the_replace(self):
        """SQLite ignores row locks, so what can be checked everywhere is that one is taken, on that row."""
        from django.db.models.query import QuerySet

        locked = []
        original = QuerySet.select_for_update

        def spy(queryset, *args, **kwargs):
            locked.append(queryset.model)
            return original(queryset, *args, **kwargs)

        with mock.patch.object(QuerySet, "select_for_update", spy):
            restore_from(self.raw, self.alpha_id)
        self.assertEqual(locked, [Zev, BankTransaction])

    def test_a_dry_run_takes_no_lock(self):
        from django.db.models.query import QuerySet

        with mock.patch.object(QuerySet, "select_for_update", side_effect=AssertionError("locked")):
            restore_from(self.raw, self.alpha_id, dry_run=True)


class AccountRelinkTests(ZevRestoreTestCase):
    def test_invoice_inbox_access_survives_staging_and_reexport_with_matching_accounts(self):
        from inbox.producers import deliver_invoice_document
        from invoices.access_tokens import revoke_active_for_invoice

        invoice = self.world.alpha_invoice
        document, _ = deliver_invoice_document(invoice, PDF_BYTES)
        revoke_active_for_invoice(invoice)
        member = self.world.member
        email = member.email
        # The staging and destination installations need the same account
        # identities. Their database ids can differ on each restore.
        for name in ("staging-member", "destination-member"):
            raw, _ = build("zev", self.world.alpha)
            member.delete()
            member = make_user(name)
            User.objects.filter(pk=member.pk).update(email=email)
            member.refresh_from_db()
            plan = restore_from(raw, self.alpha_id, dry_run=True).plan
            self.assertFalse(plan["blocked"])
            self.assertEqual(plan["accounts"]["missing"], [])
            restore_from(raw, self.alpha_id)

            self.assertIsNotNone(invoice.access_tokens.get().revoked_at)
            client = APIClient()
            client.force_authenticate(member)
            response = client.get(f"/api/v1/inbox/documents/{document.pk}/file/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), PDF_BYTES)

    def test_a_participants_account_is_found_again_by_email_even_under_a_new_id(self):
        member = self.world.member
        email = member.email
        member.delete()
        replacement = make_user("member-again", UserRole.USER)
        User.objects.filter(pk=replacement.pk).update(email=email)

        result = restore_from(self.raw, self.alpha_id)

        alice = Participant.objects.get(zev_id=self.alpha_id, party__first_name="Alice")
        self.assertEqual(alice.user_id, replacement.pk)
        self.assertEqual(result.plan["accounts"]["missing"], [])
        replacement.refresh_from_db()
        self.assertEqual(replacement.email, email)  # untouched

    def managing_account_restore(self):
        from zev.models import PartyRole
        from zev.parties import assign_role

        alice = Participant.objects.get(zev_id=self.alpha_id, party__first_name="Alice")
        assign_role(self.world.alpha, alice.party, PartyRole.REPRESENTATIVE, alice.valid_from)
        raw, _ = build()
        email = self.world.member.email
        self.world.member.delete()
        replacement = make_user("restored_manager", UserRole.USER)
        replacement.email = email
        replacement.save(update_fields=["email"])
        return raw, replacement

    def test_relinked_managing_account_is_protected_before_restore_commits(self):
        from accounts.test_api_keys import create_api_key

        raw, replacement = self.managing_account_restore()
        api_key, _secret = create_api_key(replacement)
        restore_from(raw, self.alpha_id)
        replacement.refresh_from_db()
        api_key.refresh_from_db()
        self.assertTrue(replacement.independent_login_required)
        self.assertEqual(replacement.session_version, 1)
        self.assertIsNotNone(api_key.revoked_at)

    def test_restoring_managing_access_without_login_setup_rolls_back(self):
        raw, replacement = self.managing_account_restore()
        replacement.set_unusable_password()
        replacement.save(update_fields=["password"])
        plan = restore_from(raw, self.alpha_id, dry_run=True).plan
        self.assertTrue(plan["blocked"])
        self.assertEqual(
            [(c["kind"], c["detail"]) for c in plan["conflicts"]], [("login_setup_required", replacement.email)],
        )
        before = snapshot()
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(raw, self.alpha_id)
        self.assertEqual(snapshot(), before)

    def test_a_missing_account_is_reported_and_left_unlinked(self):
        email = self.world.member.email
        self.world.member.delete()
        result = restore_from(self.raw, self.alpha_id)
        self.assertIn(email, result.plan["accounts"]["missing"])
        self.assertIsNone(Participant.objects.get(zev_id=self.alpha_id, party__first_name="Alice").user_id)
        self.assertFalse(User.objects.filter(email=email).exists(), "a restore never creates an account")

    def test_a_recreated_community_does_not_need_its_former_managers(self):
        # Nothing in a community requires an account since Zev.owner went (#761).
        Credit.objects.all().delete()
        Invoice.objects.all().delete()
        Zev.objects.all().delete()
        self.world.owner.delete()
        result = restore_from(self.raw, self.alpha_id)
        self.assertFalse(result.plan["blocked"])
        self.assertTrue(Zev.objects.filter(pk=self.alpha_id).exists())


class ConflictTests(ZevRestoreTestCase):
    def kinds(self, plan):
        return [c["kind"] for c in plan["conflicts"]]

    def test_a_clean_restore_has_no_conflicts(self):
        self.assertEqual(restore_from(self.raw, self.alpha_id, dry_run=True).plan["conflicts"], [])

    def test_spending_moved_to_another_community_cannot_be_restored_even_with_force(self):
        self.world.alpha.bank_transactions.get(dedupe_key="a" * 64).payments.all().delete()
        self.world.beta.bank_transactions.update(dedupe_key="a" * 64)
        plan = restore_from(self.raw, self.alpha_id, dry_run=True, force=True).plan
        self.assertTrue(plan["blocked"])
        self.assertEqual(self.kinds(plan), ["bank_payment_conflict"])
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(self.raw, self.alpha_id, force=True)
        self.assertFalse(self.world.alpha.bank_transactions.filter(payments__isnull=False).exists())

    def test_an_older_snapshot_cannot_release_a_reversed_shared_credit(self):
        peer = self.world.beta.bank_transactions.get()
        peer.payments.all().delete()
        BankTransaction.objects.create(
            zev=self.world.alpha, dedupe_key=peer.dedupe_key, account=peer.account, amount=peer.amount,
            currency=peer.currency, booked_on=peer.booked_on, status=BankTransaction.Status.REVERSED,
        )
        plan = restore_from(self.raw, self.alpha_id, dry_run=True, force=True).plan
        self.assertIn("bank_payment_conflict", self.kinds(plan))
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(self.raw, self.alpha_id, force=True)
        self.assertEqual(peer.remaining(), 0)

    def _restore_purged_share(self, amount):
        from django.utils import timezone

        from zev.purge import purge_zev

        original = self.world.alpha.bank_transactions.get(dedupe_key="a" * 64)
        original.amount = Decimal("100.00")
        original.save(update_fields=["amount"])
        original.payments.update(amount_chf=amount)
        self.world.beta.bank_transactions.update(dedupe_key=original.dedupe_key, amount=original.amount)
        peer = self.world.beta.bank_transactions.get()
        raw, _ = build()
        self.world.alpha.disabled_at = timezone.now()
        self.world.alpha.save(update_fields=["disabled_at"])
        purge_zev(self.world.alpha)
        remaining = Decimal("95.00") - amount
        self.assertEqual(peer.remaining(), remaining)
        self.assertFalse(restore_from(raw, self.alpha_id, dry_run=True).plan["blocked"])
        self.assertEqual(peer.remaining(), remaining)
        restore_from(raw, self.alpha_id)
        self.assertEqual(peer.remaining(), remaining)
        BankTransaction.objects.get(pk=original.pk).payments.all().delete()
        self.assertEqual(peer.remaining(), Decimal("95.00"))

    def test_restoring_a_small_purged_share_counts_it_once(self):
        self._restore_purged_share(Decimal("35.00"))

    def test_restoring_a_large_purged_share_is_not_a_conflict(self):
        self._restore_purged_share(Decimal("60.00"))

    def test_shared_spending_is_rechecked_after_taking_the_safety_backup(self):
        def spend():
            self.world.beta.bank_transactions.update(dedupe_key="a" * 64)
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id, safety_backup=spend)
        self.assertIn("bank_payment_conflict", self.kinds(caught.exception.plan))

    def test_a_sent_invoice_the_restore_would_delete_needs_force(self):
        extra = Invoice.objects.get(pk=self.world.alpha_invoice.pk)
        extra.pk = None
        extra.invoice_number = "TRF-EXTRA"
        extra.status = InvoiceStatus.PAID
        extra.save()
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id)
        self.assertEqual(self.kinds(caught.exception.plan), ["sent_invoice_deleted"])
        self.assertIn("TRF-EXTRA", caught.exception.plan["conflicts"][0]["detail"])
        self.assertTrue(Invoice.objects.filter(invoice_number="TRF-EXTRA").exists())

        restore_from(self.raw, self.alpha_id, force=True)
        self.assertFalse(Invoice.objects.filter(invoice_number="TRF-EXTRA").exists())

    def test_force_does_not_cover_a_changed_invoice_beyond_the_display_limit(self):
        invoices = []
        for i in range(22):
            extra = Invoice.objects.get(pk=self.world.alpha_invoice.pk)
            extra.pk = None
            extra.invoice_number = f"TRF-{i}"
            extra.status = InvoiceStatus.SENT
            extra.save()
            invoices.append(extra)
        preview = restore_from(self.raw, self.alpha_id, dry_run=True).plan
        listed = [c["detail"] for c in preview["conflicts"]]
        hidden = next(row for row in invoices if f"{row.invoice_number} (sent)" not in listed)
        Invoice.objects.filter(pk=hidden.pk).update(status=InvoiceStatus.PAID)
        safety = mock.Mock()
        with self.assertRaisesMessage(restore_zev.RestoreRefused, "changed since the preview"):
            restore_from(self.raw, self.alpha_id, force=True, preview=preview, safety_backup=safety)
        safety.assert_not_called()
        self.assertEqual(Invoice.objects.get(pk=hidden.pk).status, InvoiceStatus.PAID)

    def test_an_invoice_that_was_only_draft_in_the_backup_is_rolled_back_only_with_force(self):
        Invoice.objects.filter(pk=self.world.alpha_invoice.pk).update(status=InvoiceStatus.DRAFT)
        raw, _ = build()
        Invoice.objects.filter(pk=self.world.alpha_invoice.pk).update(status=InvoiceStatus.PAID)
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(raw, self.alpha_id)
        self.assertEqual(self.kinds(caught.exception.plan), ["sent_invoice_reverted"])
        self.assertIn("paid → draft", caught.exception.plan["conflicts"][0]["detail"])
        restore_from(raw, self.alpha_id, force=True)
        self.assertEqual(Invoice.objects.get(pk=self.world.alpha_invoice.pk).status, InvoiceStatus.DRAFT)

    def test_an_issued_contract_the_restore_would_delete_needs_force(self):
        alice = Participant.objects.get(zev_id=self.alpha_id, party__first_name="Alice")
        ContractIssue.objects.create(
            zev_id=self.alpha_id, participant=alice, version=2, document_number="C-NEW", language="de",
            context_hash="c" * 64, pdf=b"%PDF-new", issued_by=self.world.owner,
        )
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id)
        self.assertEqual(self.kinds(caught.exception.plan), ["contract_issue_deleted"])
        self.assertTrue(ContractIssue.objects.filter(document_number="C-NEW").exists())
        restore_from(self.raw, self.alpha_id, force=True)
        self.assertFalse(ContractIssue.objects.filter(document_number="C-NEW").exists())

    def test_a_meter_id_now_owned_by_another_community_cannot_be_forced(self):
        point = MeteringPoint.objects.get(zev_id=self.alpha_id, meter_id="ALPHA-CONS-1")
        MeteringPoint.objects.filter(pk=point.pk).update(zev_id=self.beta_id, meter_id="ALPHA-CONS-1")
        # Alpha's own copy of that point is gone from alpha; the backup still lists it there.
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id, force=True)
        conflict = caught.exception.plan["conflicts"][0]
        self.assertEqual(conflict["kind"], "meter_id_owned_by_other_zev")
        self.assertIn("Beta", conflict["detail"])
        self.assertFalse(conflict["overridable"])
        self.assertEqual(MeteringPoint.objects.get(pk=point.pk).zev_id, self.beta_id)

    def test_a_restored_primary_cannot_collide_with_another_zevs_secondary(self):
        point = MeteringPoint.objects.get(zev_id=self.alpha_id, meter_id="ALPHA-CONS-1")
        point.meter_id = "ALPHA-RENAMED"
        point.save(update_fields=["meter_id"])
        foreign = MeteringPoint.objects.filter(zev_id=self.beta_id).first()
        foreign.secondary_meter_id = "ALPHA-CONS-1"
        foreign.save(update_fields=["secondary_meter_id"])
        before = zev_rows(self.alpha_id)
        for dry_run in (True, False):
            if dry_run:
                result = restore_from(self.raw, self.alpha_id, dry_run=True, force=True)
                self.assertIn("meter_id_owned_by_other_zev", self.kinds(result.plan))
            else:
                with self.assertRaises(restore_zev.RestoreRefused):
                    restore_from(self.raw, self.alpha_id, force=True)
            self.assertEqual(zev_rows(self.alpha_id), before)

    def test_a_referenced_price_source_that_no_longer_exists_cannot_be_forced(self):
        def edit(members, manifest):
            name = f"zevs/{self.alpha_id}/tariffs.jsonl"
            records = lines(members, name)
            tariff = next(r for r in records if r["model"] == "tariffs.tariff")
            tariff["fields"]["dynamic_source"] = "9d2b5f0e-0000-4000-8000-000000000001"
            put_lines(members, name, records)

        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(tamper(self.raw, edit), self.alpha_id, force=True)
        self.assertEqual(self.kinds(caught.exception.plan), ["referenced_row_missing"])

    def test_a_running_export_blocks_it_even_with_force(self):
        ExportJob.objects.create(zev_id=self.alpha_id, requester=self.world.owner, status="running")
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id, force=True)
        self.assertEqual(self.kinds(caught.exception.plan), ["export_in_progress"])

    def test_another_restore_of_the_same_community_blocks_it(self):
        other = RestoreJob.objects.create(target_zev_id=self.alpha_id, status=BackupJobStatus.RUNNING)
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id)
        self.assertEqual(self.kinds(caught.exception.plan), ["restore_in_progress"])
        # ...but a job does not block itself.
        restore_from(self.raw, self.alpha_id, exclude_job=other.pk)

    def test_a_refusal_changes_nothing(self):
        ExportJob.objects.create(zev_id=self.alpha_id, requester=self.world.owner, status="queued")
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(self.raw, self.alpha_id, force=True)
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_the_conflict_list_is_capped_and_says_how_many_more(self):
        template = Invoice.objects.get(pk=self.world.alpha_invoice.pk)
        for n in range(restore_zev._MAX_LISTED + 5):
            template.pk = None
            template.invoice_number = f"TRF-X-{n:03d}"
            template.status = InvoiceStatus.SENT
            template.save()
        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id)
        details = [c["detail"] for c in caught.exception.plan["conflicts"]]
        self.assertEqual(len(details), restore_zev._MAX_LISTED + 1)
        self.assertEqual(details[-1], "and 5 more")


class DryRunTests(ZevRestoreTestCase):
    def test_pre_upgrade_community_archive_requires_the_matching_release(self):
        def before_recovery_upgrade(members, manifest):
            for name in ("0035_recovery_code_slots", "0036_wrap_recovery_codes"):
                manifest["migrations"]["accounts"].remove(name)

        raw, _ = build("zev", self.world.alpha)
        old = tamper(raw, before_recovery_upgrade)
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        with self.assertRaisesMessage(restore.RestoreError, "MFA recovery code upgrade"):
            restore_from(old, self.alpha_id, dry_run=True)
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_a_dry_run_returns_the_plan_and_writes_nothing(self):
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        result = restore_from(self.raw, self.alpha_id, dry_run=True)
        self.assertEqual(zev_rows(self.alpha_id), damaged)
        sections = result.plan["sections"]
        self.assertGreater(sections["readings"]["backup"], sections["readings"]["current"])
        self.assertEqual(sections["readings"]["current"], 0)
        self.assertTrue(sections["audit_events"]["kept"])
        self.assertEqual(result.plan["zev"]["current_name"], "Damaged")
        self.assertEqual(result.plan["zev"]["name"], "Alpha")
        self.assertIsNone(result.plan["restored"])

    def test_a_dry_run_reports_refusals_instead_of_raising(self):
        ExportJob.objects.create(zev_id=self.alpha_id, requester=self.world.owner, status="running")
        result = restore_from(self.raw, self.alpha_id, dry_run=True)
        self.assertTrue(result.plan["blocked"])
        self.assertEqual(result.plan["conflicts"][0]["kind"], "export_in_progress")

    def test_a_dry_run_shows_accounts_that_would_not_be_found(self):
        email = self.world.member.email
        self.world.member.delete()
        result = restore_from(self.raw, self.alpha_id, dry_run=True)
        self.assertEqual(result.plan["accounts"]["missing"], [email])
        self.assertEqual(result.plan["accounts"]["relink"], 1)

    def test_a_dry_run_never_takes_a_safety_backup(self):
        safety = mock.Mock()
        restore_from(self.raw, self.alpha_id, dry_run=True, safety_backup=safety)
        safety.assert_not_called()

    def test_a_dry_run_finds_records_the_schema_cannot_hold(self):
        def edit(members, manifest):
            name = f"zevs/{self.alpha_id}/participants.jsonl"
            records = lines(members, name)
            records[0]["fields"]["no_such_column"] = "Secret Name"
            put_lines(members, name, records)

        with self.assertRaises(restore.RestoreError) as caught:
            restore_from(tamper(self.raw, edit), self.alpha_id, dry_run=True)
        self.assertNotIn("Secret Name", str(caught.exception))


class SafetyBackupTests(ZevRestoreTestCase):
    def test_a_failure_to_publish_rolls_back_the_replacement(self):
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        publish = mock.Mock(side_effect=restore.RestoreError("claim lost"))
        with self.assertRaisesMessage(restore.RestoreError, "claim lost"):
            restore_from(self.raw, self.alpha_id, publish=publish)
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_a_rename_during_the_safety_backup_invalidates_the_preview_under_lock(self):
        self.damage_alpha()
        preview = restore_from(self.raw, self.alpha_id, dry_run=True).plan

        def safety():
            Zev.objects.filter(pk=self.alpha_id).update(name="Changed during safety backup")
            return "safety-job-id"

        with self.assertRaisesMessage(restore_zev.RestoreRefused, "changed since the preview"):
            restore_from(self.raw, self.alpha_id, preview=preview, safety_backup=safety)
        self.assertEqual(Zev.objects.get(pk=self.alpha_id).name, "Changed during safety backup")

    def test_force_does_not_cover_another_loss_during_the_safety_backup(self):
        Invoice.objects.filter(pk=self.world.alpha_invoice.pk).update(status=InvoiceStatus.PAID)
        preview = restore_from(self.raw, self.alpha_id, dry_run=True).plan
        self.assertTrue(preview["conflicts"])

        def safety():
            alice = Participant.objects.get(zev_id=self.alpha_id, party__first_name="Alice")
            ContractIssue.objects.create(
                zev_id=self.alpha_id, participant=alice, version=2, document_number="C-LATE", language="de",
                context_hash="c" * 64, pdf=b"%PDF-new", issued_by=self.world.owner,
            )
            return "safety-job-id"

        with self.assertRaisesMessage(restore_zev.RestoreRefused, "changed since the preview"):
            restore_from(self.raw, self.alpha_id, force=True, preview=preview, safety_backup=safety)
        self.assertTrue(ContractIssue.objects.filter(document_number="C-LATE").exists())

    def test_recreation_cannot_replace_a_community_that_appeared_after_planning(self):
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        evaluate = restore_zev.evaluate

        def initially_absent(*args, **kwargs):
            plan = evaluate(*args, **kwargs)
            if not kwargs.get("lock"):
                plan["zev"]["exists_now"] = False
            return plan

        safety = mock.Mock()
        with mock.patch.object(restore_zev, "evaluate", initially_absent):
            with self.assertRaisesMessage(restore_zev.RestoreRefused, "changed since the preview"):
                restore_from(self.raw, self.alpha_id, force=True, safety_backup=safety)
        safety.assert_not_called()
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_an_existing_community_needs_the_completed_safety_backup_id(self):
        with self.assertRaisesMessage(restore.RestoreError, "without a safety backup"):
            restore_from(self.raw, self.alpha_id, safety_backup=lambda: None)

    def test_it_runs_after_the_plan_passes_and_before_the_first_write(self):
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        seen = {}

        def safety():
            seen["rows_at_that_moment"] = zev_rows(self.alpha_id)
            return "safety-job-id"

        result = restore_from(self.raw, self.alpha_id, safety_backup=safety)
        self.assertEqual(seen["rows_at_that_moment"], damaged)
        self.assertEqual(result.plan["safety_backup_id"], "safety-job-id")
        self.assertEqual(result.safety_backup_id, "safety-job-id")

    def test_a_failing_safety_backup_stops_everything(self):
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)

        def safety():
            raise restore.RestoreError("The safety backup failed, so nothing was restored.")

        with self.assertRaises(restore.RestoreError):
            restore_from(self.raw, self.alpha_id, safety_backup=safety)
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_conflicts_are_checked_again_under_the_lock_after_the_safety_backup(self):
        """Minutes can pass between the plan and the first write; the world can change in them."""
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)

        def safety():
            ExportJob.objects.create(zev_id=self.alpha_id, requester=self.world.owner, status="running")
            return "safety-job-id"

        with self.assertRaises(restore_zev.RestoreRefused) as caught:
            restore_from(self.raw, self.alpha_id, safety_backup=safety)
        self.assertEqual([c["kind"] for c in caught.exception.plan["conflicts"]], ["export_in_progress"])
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_it_is_not_taken_for_a_refused_restore(self):
        ExportJob.objects.create(zev_id=self.alpha_id, requester=self.world.owner, status="running")
        safety = mock.Mock()
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(self.raw, self.alpha_id, safety_backup=safety)
        safety.assert_not_called()

    def test_it_is_not_taken_for_a_community_that_does_not_exist_yet(self):
        Credit.objects.filter(zev_id=self.alpha_id).delete()
        Invoice.objects.filter(zev_id=self.alpha_id).delete()
        Zev.objects.filter(pk=self.alpha_id).delete()
        safety = mock.Mock()
        restore_from(self.raw, self.alpha_id, safety_backup=safety)
        safety.assert_not_called()


class RollbackTests(ZevRestoreTestCase):
    def test_a_failure_late_in_the_restore_leaves_the_community_as_it_was(self):
        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        with (
            mock.patch.object(restore_zev, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw, self.alpha_id)
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_a_pdf_that_was_overwritten_is_put_back_when_the_restore_fails(self):
        default_storage.delete(self.alpha_pdf)
        default_storage.save(self.alpha_pdf, io.BytesIO(b"the current pdf, newer than the backup"))
        with (
            mock.patch.object(restore_zev, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw, self.alpha_id)
        with default_storage.open(self.alpha_pdf, "rb") as stored:
            self.assertEqual(stored.read(), b"the current pdf, newer than the backup")

    def test_dangling_references_roll_everything_back(self):
        def edit(members, manifest):
            name = f"zevs/{self.alpha_id}/invoices.jsonl"
            records = lines(members, name)
            invoice = next(r for r in records if r["model"] == "invoices.invoice")
            invoice["fields"]["participant"] = "9d2b5f0e-0000-4000-8000-000000000002"
            put_lines(members, name, records)

        self.damage_alpha()
        damaged = zev_rows(self.alpha_id)
        with self.assertRaises(restore.RestoreError):
            restore_from(tamper(self.raw, edit), self.alpha_id)
        self.assertEqual(zev_rows(self.alpha_id), damaged)

    def test_the_trail_and_other_communities_survive_a_failed_restore(self):
        outside = rows_outside(self.alpha_id)
        with (
            mock.patch.object(restore_zev, "_reconcile_sequences", side_effect=IntegrityError("boom")),
            self.assertRaises(restore.RestoreError),
        ):
            restore_from(self.raw, self.alpha_id)
        self.assertEqual(rows_outside(self.alpha_id), outside)


class MetadataTests(ZevRestoreTestCase):
    def test_the_plan_describes_the_backup_it_came_from(self):
        plan = restore_from(self.raw, self.alpha_id, dry_run=True).plan
        self.assertEqual(plan["backup"]["scope"], "instance")
        self.assertEqual(plan["backup"]["created_at"], self.manifest["created_at"])
        self.assertEqual(plan["media"]["files"], 1)
        self.assertTrue(json.dumps(plan))  # the plan is stored as JSON


class AccessGrantRestoreTests(ZevRestoreTestCase):
    """Grants are a kept section: rolling a community back leaves today's access alone (#761)."""

    def test_live_team_links_require_explicit_handover_before_restore(self):
        from django.utils import timezone
        from zev import access
        from zev.models import Party, Team, TeamMembership, ZevPartyRole

        team = Team.objects.create(name="Live agency")
        lead = make_user("only_team_manager")
        TeamMembership.objects.create(team=team, user=lead, role="admin")
        party = Party.objects.create(zev_id=self.alpha_id, team=team, kind="organisation", organisation_name="Agency")
        ZevAccessGrant.objects.filter(zev_id=self.alpha_id).delete()
        ZevPartyRole.objects.filter(zev_id=self.alpha_id, role__in=["issuer", "representative"]).delete()
        ZevPartyRole.objects.create(zev_id=self.alpha_id, party=party, role="issuer", valid_from=timezone.localdate())
        self.assertTrue(access.can_manage(lead, self.alpha_id))
        plan = restore_from(self.raw, self.alpha_id, dry_run=True, force=True).plan
        self.assertTrue(plan["blocked"])
        self.assertIn({"kind": "team_link", "detail": "Agency", "overridable": False}, plan["conflicts"])
        with self.assertRaises(restore_zev.RestoreRefused):
            restore_from(self.raw, self.alpha_id, force=True)
        party.refresh_from_db()
        self.assertEqual(party.team_id, team.pk)

    def test_restore_does_not_reinstate_team_access(self):
        from zev.models import Party, Team, TeamMembership

        team = Team.objects.create(name="Former agency")
        TeamMembership.objects.create(team=team, user=make_user("former"), role="admin")
        party = Party.objects.create(zev_id=self.alpha_id, team=team, kind="organisation", organisation_name="Agency")
        ZevAccessGrant.objects.create(zev_id=self.alpha_id, team=team, role="manager")
        raw, _ = build()
        team.delete()
        restore_from(raw, self.alpha_id)
        party.refresh_from_db()
        self.assertIsNone(party.team_id)
        self.assertFalse(ZevAccessGrant.objects.filter(zev_id=self.alpha_id, team__isnull=False).exists())

    def test_existing_grants_are_left_exactly_as_they_are(self):
        from zev.models import ZevAccessGrant, ZevAccessRole

        viewer = make_user("restore_viewer", UserRole.USER)
        ZevAccessGrant.objects.create(zev_id=self.alpha_id, user=viewer, role=ZevAccessRole.VIEWER)
        before = list(ZevAccessGrant.objects.filter(zev_id=self.alpha_id).order_by("pk").values())
        self.damage_alpha()
        result = restore_from(self.raw, self.alpha_id)
        self.assertTrue(result.plan["sections"]["access_grants"]["kept"])
        self.assertEqual(list(ZevAccessGrant.objects.filter(zev_id=self.alpha_id).order_by("pk").values()), before)

    def test_a_recreated_community_starts_without_managers(self):
        # Grants are not restored; an admin grants access afterwards.
        Credit.objects.filter(zev_id=self.alpha_id).delete()
        Invoice.objects.filter(zev_id=self.alpha_id).delete()
        Zev.objects.filter(pk=self.alpha_id).delete()
        restore_from(self.raw, self.alpha_id)
        self.assertFalse(ZevAccessGrant.objects.filter(zev_id=self.alpha_id).exists())


BK_CONS_ID = "CH9999901234500000000000000000055"
BK_ALIAS_ID = "CH9999901234500000000000000000066"
BK_C38 = '<rsm:VSENationalCode>C38</rsm:VSENationalCode>'


class SdatProvenanceRestoreTests(TestCase):
    """Backup/restore preserves SDAT-CH provenance, quality, aliases and held rows."""

    def _delivery(self, zev, user, values, *, creation, status="9", reason="E88", delivery_id, doc):
        from metering.importers.sdatch_importer import import_sdatch
        from testing.sdat import build_block, build_e66
        from django.core.files.uploadedfile import SimpleUploadedFile

        obs = "".join(
            f"<rsm:Observation><rsm:Position><rsm:Sequence>{seq}</rsm:Sequence></rsm:Position>"
            f"<rsm:Volume>{value}</rsm:Volume></rsm:Observation>"
            for seq, value in zip(range(1, 5), values)
        )
        reason_xml = BK_C38 if reason == "C38" else '<rsm:ebIXCode>E88</rsm:ebIXCode>'
        content = build_e66(
            [build_block(BK_CONS_ID, obs, doc=doc)],
            status=status, creation=creation, delivery_id=delivery_id, reason_xml=reason_xml,
        )
        return import_sdatch(SimpleUploadedFile("delivery.xml", content), zev, user)

    def test_provenance_quality_aliases_and_held_rows_come_back_exactly(self):
        from decimal import Decimal

        from metering.models import ImportLog, QuarantinedReading
        from testing.helpers import create_managed_zev
        from zev.models import MeteringPoint, MeteringPointType

        owner = make_user("bk_sdat_owner", UserRole.USER)
        zev = create_managed_zev(name="BK SDAT ZEV", owner=owner, zev_type="vzev", invoice_prefix="BK")
        MeteringPoint.objects.create(
            zev=zev, meter_id=BK_CONS_ID, secondary_meter_id=BK_ALIAS_ID,
            meter_type=MeteringPointType.CONSUMPTION,
        )
        billed = self._delivery(zev, owner, ["101", "102", "103", "104"],
                                creation="2025-06-04T10:00:00Z", delivery_id="BK-D0", doc="BK-D0-BLK")
        held = self._delivery(zev, owner, ["50", "51", "52", "53"],
                              creation="2025-06-05T10:00:00Z", reason="C38",
                              delivery_id="BK-H0", doc="BK-H0-BLK")
        self.assertEqual(billed.result_status, "accepted")
        self.assertEqual(held.result_status, "held")
        self.assertEqual(len(billed.reading_changes), 4)
        before = zev_rows(zev.pk)
        raw, _ = build("zev", zev)

        MeterReading.objects.filter(metering_point__zev=zev).delete()
        QuarantinedReading.objects.filter(metering_point__zev=zev).delete()
        ImportLog.objects.filter(zev=zev).delete()
        restore_from(raw, zev.pk)

        self.assertEqual(zev_rows(zev.pk), before)
        point = MeteringPoint.objects.get(zev=zev)
        self.assertEqual(point.secondary_meter_id, BK_ALIAS_ID)
        reading = MeterReading.objects.filter(metering_point=point).order_by("timestamp").first()
        self.assertEqual(reading.business_reason, "E88")
        self.assertEqual(reading.source_delivery_id, "BK-D0")
        quarantined = QuarantinedReading.objects.filter(metering_point=point).order_by("timestamp").first()
        self.assertEqual(quarantined.business_reason, "C38")
        self.assertEqual(quarantined.condition, "")
        self.assertEqual(quarantined.energy_kwh, Decimal("50"))
        log = ImportLog.objects.get(zev=zev, source_delivery__delivery_id="BK-D0")
        self.assertEqual(log.result_status, "accepted")
        self.assertEqual(len(log.reading_changes), 4)
        self.assertIn("quarantine_overwritten", log.result_counts)

    def test_replace_guards_select_identically_after_restore(self):
        from decimal import Decimal

        from metering.models import ImportLog, MeterReading, QuarantinedReading
        from testing.helpers import create_managed_zev
        from zev.models import MeteringPoint, MeteringPointType

        owner = make_user("bk_sdat_owner2", UserRole.USER)
        zev = create_managed_zev(name="BK SDAT ZEV 2", owner=owner, zev_type="vzev", invoice_prefix="BJ")
        MeteringPoint.objects.create(
            zev=zev, meter_id=BK_CONS_ID, meter_type=MeteringPointType.CONSUMPTION,
        )
        self._delivery(zev, owner, ["101", "102", "103", "104"],
                       creation="2025-06-04T10:00:00Z", delivery_id="BK2-D0", doc="BK2-D0-BLK")
        self._delivery(zev, owner, ["50", "51", "52", "53"],
                       creation="2025-06-05T10:00:00Z", reason="C38",
                       delivery_id="BK2-H0", doc="BK2-H0-BLK")
        raw, _ = build("zev", zev)
        MeterReading.objects.filter(metering_point__zev=zev).delete()
        QuarantinedReading.objects.filter(metering_point__zev=zev).delete()
        ImportLog.objects.filter(zev=zev).delete()
        restore_from(raw, zev.pk)

        replay = self._delivery(zev, owner, ["101", "102", "103", "104"],
                                creation="2025-06-04T10:00:00Z", delivery_id="BK2-D0R", doc="BK2-D0-BLK")
        self.assertEqual(replay.result_status, "unchanged")
        self.assertEqual(replay.result_counts["duplicate"], 4)
        newer = self._delivery(zev, owner, ["201", "202", "203", "204"],
                               creation="2025-06-06T10:00:00Z", status="5",
                               delivery_id="BK2-D1", doc="BK2-D1-BLK")
        self.assertEqual(newer.result_status, "accepted")
        self.assertEqual(newer.result_counts["overwritten"], 4)
        kept = list(MeterReading.objects.filter(metering_point__zev=zev).order_by("timestamp").values_list("energy_kwh", flat=True))
        self.assertEqual(kept, [Decimal("201"), Decimal("202"), Decimal("203"), Decimal("204")])
