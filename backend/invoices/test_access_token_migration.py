"""Upgrade legacy invoice links to one live link per invoice."""

from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.factories import InvoiceFactory, OwnerFactory
from testing.migrations import MigrationTestCase

from . import access_tokens
from .models import InvoiceAccessToken


class LegacyInvoiceLinkTests(MigrationTestCase):
    before = [("invoices", "0039_bank_payments")]
    after = [("invoices", "0040_one_unrevoked_access_token_per_invoice")]

    def setUp(self):
        super().setUp()
        self.owner = OwnerFactory()
        self.invoice = InvoiceFactory(zev__owner=self.owner, zev__participant_invoice_access=True)
        self.other = InvoiceFactory(zev=self.invoice.zev, participant=self.invoice.participant)
        self.other_zev = InvoiceFactory(zev__participant_invoice_access=True)
        historical = self.migrate(self.before)
        self.Token = historical.get_model("invoices", "InvoiceAccessToken")
        self.Invoice = historical.get_model("invoices", "Invoice")
        self.cleanups = AuditEvent.objects.filter(action_type="invoice_link.legacy_retired")
        self.now = timezone.now()

    def link(self, invoice, number, *, days_ago=0, revoked_at=None, last_used_at=None):
        prefix, secret = access_tokens.generate()
        token = self.Token.objects.create(
            pk=UUID(int=number), invoice_id=invoice.pk, prefix=prefix, secret=secret,
            revoked_at=revoked_at, last_used_at=last_used_at,
        )
        self.Token.objects.filter(pk=token.pk).update(created_at=self.now - timedelta(days=days_ago))
        return token

    def live(self):
        return set(self.Token.objects.filter(revoked_at__isnull=True).values_list("pk", flat=True))

    def test_upgrade_keeps_the_newest_link_and_honours_previous_revocations(self):
        retired = self.link(self.invoice, 1, days_ago=1)
        self.link(self.invoice, 3)
        winner = self.link(self.invoice, 2)  # Same timestamp, lower UUID wins.
        self.link(self.other, 4, days_ago=1)
        revoked = self.link(self.other, 5, revoked_at=self.now)
        single = self.link(self.other_zev, 6)
        printed = self.Token.objects.filter(invoice_id=self.invoice.pk, revoked_at__isnull=True).first()
        self.assertEqual(printed.pk, winner.pk)

        with redirect_stdout(StringIO()) as output:
            self.migrate(self.after)

        for value in (
            self.invoice.invoice_number, str(self.invoice.pk),
            retired.prefix, retired.secret, winner.prefix, winner.secret,
        ):
            self.assertNotIn(value, output.getvalue())

        self.assertSetEqual(self.live(), {winner.pk, single.pk})
        self.assertEqual(self.Token.objects.count(), 6)
        self.assertEqual(self.Token.objects.get(pk=revoked.pk).revoked_at, revoked.revoked_at)
        self.assertEqual(self.Token.objects.get(invoice_id=self.invoice.pk, revoked_at__isnull=True).secret, printed.secret)
        self.assertFalse(AuditEvent.objects.filter(action_type="invoice_link.revoked").exists())
        self.assertEqual(self.cleanups.count(), 2)
        event = self.cleanups.get(target_id=str(self.invoice.pk))
        self.assertEqual(event.target_display, self.invoice.invoice_number)
        self.assertEqual(event.zev_id, self.invoice.zev_id)
        self.assertEqual(event.source, "system")
        self.assertIsNone(event.actor_user_id)
        self.assertEqual(event.metadata_json, {
            "count": 2, "retained_id": str(winner.pk),
            "retired_at": self.Token.objects.get(pk=retired.pk).revoked_at.isoformat(),
        })
        prefix, secret = access_tokens.generate()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.Token.objects.create(invoice_id=self.invoice.pk, prefix=prefix, secret=secret)

        closed = self.cleanups.get(target_id=str(self.other.pk))
        self.assertEqual(closed.metadata_json["count"], 1)
        self.assertIsNone(closed.metadata_json["retained_id"])

        # Removing the constraint cannot restore access through retired copies.
        self.migrate(self.before)
        self.assertSetEqual(self.live(), {winner.pk, single.pk})

        self.migrate(self.after)
        self.assertSetEqual(self.live(), {winner.pk, single.pk})
        self.assertEqual(self.cleanups.count(), 2)

    def test_upgrade_preserves_the_link_an_old_revoker_selected(self):
        self.link(self.invoice, 1, days_ago=2, last_used_at=self.now)
        newest = self.link(self.invoice, 2, days_ago=1)
        selected = self.Token.objects.filter(invoice_id=self.invoice.pk, revoked_at__isnull=True).first()
        self.assertEqual(selected.pk, newest.pk)

        self.migrate(self.after)
        self.assertSetEqual(self.live(), {newest.pk})

        # An old request saves the row it read before cleanup took the table lock.
        selected.revoked_at = timezone.now()
        selected.save(update_fields=["revoked_at"])
        self.assertSetEqual(self.live(), set())

    def test_reapplication_honours_a_later_partial_revocation(self):
        self.link(self.invoice, 1, days_ago=2)
        self.link(self.invoice, 2, days_ago=1)
        self.link(self.other_zev, 4, days_ago=2)
        self.link(self.other_zev, 5, days_ago=1)
        self.migrate(self.after)
        self.migrate(self.before)
        self.link(self.invoice, 3, revoked_at=timezone.now())
        # A scoped restore can have the token history without the original
        # cleanup event. Another community's evidence must never suffice.
        AuditEvent.objects.filter(zev_id=self.other_zev.zev_id).delete()

        self.migrate(self.after)
        self.assertSetEqual(self.live(), set())
        self.assertEqual(self.cleanups.filter(metadata_json__retained_id=None).count(), 2)

    def test_cleanup_reads_and_writes_in_batches(self):
        invoices = self.Invoice.objects.bulk_create([
            self.Invoice(zev_id=self.invoice.zev_id, participant_id=self.invoice.participant_id,
                    period_start=self.invoice.period_start, period_end=self.invoice.period_end,
                    invoice_number=f"legacy-{n}")
            for n in range(501)
        ])
        self.Token.objects.bulk_create([
            self.Token(invoice_id=invoice.pk, prefix=prefix, secret=secret)
            for invoice in invoices for prefix, secret in (access_tokens.generate(), access_tokens.generate())
        ])

        with CaptureQueriesContext(connection) as queries:
            self.migrate(self.after)

        self.assertEqual(self.cleanups.count(), len(invoices))
        self.assertEqual(len(self.live()), len(invoices))
        statements = [q["sql"] for q in queries]
        self.assertFalse(any('FROM "invoices_invoice" WHERE' in sql for sql in statements))
        self.assertLessEqual(sum('UPDATE "invoices_invoiceaccesstoken"' in sql for sql in statements), 2)

    def test_upgrade_leaves_a_revoked_and_reissued_link_alone(self):
        revoked_at = self.now - timedelta(days=1)
        # An earlier visit does not bring a revoked link back.
        old = self.link(self.invoice, 1, days_ago=2, revoked_at=revoked_at, last_used_at=revoked_at)
        current = self.link(self.invoice, 2)
        # A duplicate makes the cleanup touch this invoice's links.
        older_history = self.link(self.other, 3, days_ago=3, revoked_at=revoked_at)
        self.link(self.other, 4, days_ago=1)
        newest = self.link(self.other, 5)

        self.migrate(self.after)

        self.assertSetEqual(self.live(), {current.pk, newest.pk})
        for history in (old, older_history):
            self.assertEqual(self.Token.objects.get(pk=history.pk).revoked_at, revoked_at)
        self.assertEqual(self.cleanups.get().target_id, str(self.other.pk))

    def test_only_links_issued_after_the_last_revocation_can_survive(self):
        # A second render could insert its link after the old action selected
        # a token but before it wrote revoked_at. Even an opened copy must die.
        revoked_at = self.now - timedelta(days=1)
        self.link(self.invoice, 1, days_ago=3, revoked_at=revoked_at)
        opened = self.link(self.invoice, 2, days_ago=2, last_used_at=self.now)
        self.link(self.invoice, 3, days_ago=1)
        self.link(self.other, 4, days_ago=3, revoked_at=revoked_at)
        self.link(self.other, 5, days_ago=2, last_used_at=self.now)
        replacement = self.link(self.other, 6)

        self.assertIn(opened.pk, self.live())
        self.migrate_to_latest()

        self.assertSetEqual(self.live(), {replacement.pk})
        self.assertEqual(self.cleanups.count(), 2)
        self.assertIsNone(access_tokens.resolve(opened.prefix, opened.secret))
        fresh = access_tokens.get_or_create_for_invoice(self.invoice)
        self.assertEqual(access_tokens.resolve(fresh.prefix, fresh.secret), fresh)

    def test_revocation_also_covers_duplicates_before_the_constraint_is_installed(self):
        # Exercise the current API with encrypted rows but no uniqueness constraint.
        self.migrate_to_latest()
        self.Token = InvoiceAccessToken
        with connection.schema_editor() as editor:
            editor.remove_constraint(self.Token, self.Token._meta.constraints[0])
        self.link(self.invoice, 1, days_ago=1)
        printed = self.link(self.invoice, 2)
        other = self.link(self.other, 3)
        client = APIClient()
        client.force_authenticate(self.owner)

        response = client.post(f"/api/v1/invoices/invoices/{self.invoice.pk}/revoke-access/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["access_link"])
        self.assertSetEqual(self.live(), {other.pk})
        event = AuditEvent.objects.get(action_type="invoice_link.revoked")
        self.assertEqual(event.metadata_json, {"token_prefix": printed.prefix})
        self.assertFalse(self.cleanups.exists())

    def test_revoking_after_the_upgrade_disables_every_printed_copy(self):
        older = self.link(self.invoice, 1, days_ago=1)
        current = self.link(self.invoice, 2)
        other = self.link(self.other, 3)
        client = APIClient()
        client.force_authenticate(self.owner)

        def statuses():
            return [
                client.get(
                    f"/api/v1/public/invoices/{token.prefix}/",
                    HTTP_AUTHORIZATION=f"Bearer {token.secret}",
                ).status_code
                for token in (older, current, other)
            ]

        self.assertSetEqual(self.live(), {older.pk, current.pk, other.pk})
        self.migrate_to_latest()
        self.assertEqual(statuses(), [404, 200, 200])

        response = client.post(f"/api/v1/invoices/invoices/{self.invoice.pk}/revoke-access/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["access_link"])
        self.assertEqual(statuses(), [404, 404, 200])
        self.assertEqual(AuditEvent.objects.filter(action_type="invoice_link.revoked").count(), 1)
