"""The per-ZEV access grant model and the helpers that read it (#761, spec §4–§5).

Nothing reads grants for access yet (that is step 4 of the rollout); this pins
the model, the helpers and ``grant_manager``, which makes the account that creates
or imports a ZEV its manager (``Zev.owner`` is gone, ADR 0028).
"""

import io
from datetime import date, timedelta
from unittest import mock

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext

from accounts.models import UserRole
from invoices.models import Credit, Invoice
from testing.helpers import make_user, create_managed_zev
from zev import access
from zev.models import Participant, Party, PartyRole, Zev, ZevAccessGrant, ZevAccessRole
from zev.parties import assign_role

TODAY = date(2026, 6, 15)
MANAGER, VIEWER = ZevAccessRole.MANAGER, ZevAccessRole.VIEWER


def on_day(day):
    """Pin ``access``'s idea of today."""
    return mock.patch("zev.access._today", return_value=day)


class GrantTestCase(TestCase):
    def setUp(self):
        patcher = on_day(TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.owner = make_user("ga_owner", UserRole.USER)
        self.other = make_user("ga_other", UserRole.USER)
        self.zev = create_managed_zev(name="Grant ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="G")

    def grant(self, user, role=VIEWER, valid_from=date(2026, 1, 1), valid_to=None):
        return ZevAccessGrant.objects.create(
            zev=self.zev, user=user, role=role, valid_from=valid_from, valid_to=valid_to,
        )


class ZevAccessGrantModelTests(GrantTestCase):
    def test_one_open_grant_per_account_and_zev(self):
        self.grant(self.other)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.grant(self.other, role=MANAGER)

    def test_a_closed_grant_and_an_open_one_may_coexist(self):
        self.grant(self.other, valid_to=date(2026, 3, 31))
        self.grant(self.other, valid_from=date(2026, 4, 1))
        self.assertEqual(ZevAccessGrant.objects.filter(zev=self.zev, user=self.other).count(), 2)

    def test_window_must_not_end_before_it_starts(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.grant(self.other, valid_from=date(2026, 5, 1), valid_to=date(2026, 4, 30))

    def test_revoke_ends_the_window_yesterday(self):
        grant = access.revoke(self.grant(self.other))
        self.assertEqual(grant.valid_to, TODAY - timedelta(days=1))
        self.assertFalse(access.can_view(self.other, self.zev))

    def test_revoking_a_grant_that_never_took_effect_deletes_it(self):
        pending = self.grant(self.other, valid_from=TODAY)
        self.assertIsNone(access.revoke(pending))
        self.assertFalse(ZevAccessGrant.objects.filter(pk=pending.pk).exists())

    def test_revoking_an_ended_grant_changes_nothing(self):
        ended = self.grant(self.other, valid_to=date(2026, 2, 28))
        access.revoke(ended)
        ended.refresh_from_db()
        self.assertEqual(ended.valid_to, date(2026, 2, 28))

    def test_change_role_ends_one_row_and_opens_another(self):
        old = self.grant(self.other)
        new = access.change_role(old, MANAGER, by=self.owner)
        old.refresh_from_db()
        self.assertEqual(old.valid_to, TODAY - timedelta(days=1))
        self.assertEqual((new.role, new.valid_from, new.valid_to, new.granted_by), (MANAGER, TODAY, None, self.owner))
        access.invalidate(self.other)
        self.assertTrue(access.can_manage(self.other, self.zev))


class AccessHelperTests(GrantTestCase):
    def test_manager_viewer_and_stranger(self):
        viewer = make_user("ga_viewer", UserRole.USER)
        self.grant(viewer)
        cases = {
            # user: (can_manage, can_view)
            self.owner: (True, True),
            viewer: (False, True),
            self.other: (False, False),
        }
        for user, (manage, view) in cases.items():
            with self.subTest(user=user.username):
                self.assertEqual(access.can_manage(user, self.zev), manage)
                self.assertEqual(access.can_view(user, self.zev.pk), view)

    def test_ids_may_be_given_as_strings_and_garbage_is_refused(self):
        self.assertTrue(access.can_manage(self.owner, str(self.zev.pk)))
        self.assertFalse(access.can_view(self.owner, "not-a-uuid"))
        self.assertFalse(access.can_view(self.owner, None))

    def test_admin_may_do_everything_without_a_grant(self):
        admin = make_user("ga_admin", UserRole.ADMIN)
        self.assertTrue(access.can_manage(admin, self.zev))
        self.assertTrue(access.can_view(admin, self.zev))
        self.assertEqual(access.managed_zev_ids(admin), frozenset())

    def test_anonymous_may_do_nothing(self):
        from django.contrib.auth.models import AnonymousUser

        anonymous = AnonymousUser()
        self.assertFalse(access.can_view(anonymous, self.zev))
        self.assertEqual(access.viewable_zev_ids(anonymous), frozenset())

    def test_id_sets(self):
        self.assertEqual(access.managed_zev_ids(self.owner), {self.zev.pk})
        self.assertEqual(access.viewable_zev_ids(self.owner), {self.zev.pk})
        self.grant(self.other)
        self.assertEqual(access.managed_zev_ids(self.other), frozenset())
        self.assertEqual(access.viewable_zev_ids(self.other), {self.zev.pk})

    def test_window_bounds_are_inclusive_and_future_grants_inactive(self):
        cases = {
            "starts today": (TODAY, None, True),
            "ends today": (date(2026, 1, 1), TODAY, True),
            "ended yesterday": (date(2026, 1, 1), TODAY - timedelta(days=1), False),
            "starts tomorrow": (TODAY + timedelta(days=1), None, False),
        }
        for label, (valid_from, valid_to, active) in cases.items():
            with self.subTest(label):
                user = make_user(f"ga_{label.replace(' ', '_')}", UserRole.USER)
                self.grant(user, valid_from=valid_from, valid_to=valid_to)
                self.assertEqual(access.can_view(user, self.zev), active)

    def test_participant_zev_ids_skip_ended_rows_unless_asked(self):
        live = Participant.objects.create(
            zev=self.zev, user=self.other, first_name="L", last_name="Live", valid_from=date(2026, 1, 1),
        )
        other_zev = create_managed_zev(name="Old ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="O")
        Participant.objects.create(
            zev=other_zev, user=self.other, first_name="E", last_name="Ended",
            valid_from=date(2025, 1, 1), valid_to=TODAY - timedelta(days=1),
        )
        self.assertEqual(access.participant_zev_ids(self.other), {live.zev_id})
        self.assertEqual(access.participant_zev_ids(self.other, include_ended=True), {self.zev.pk, other_zev.pk})

    def test_future_participant_rows_count_as_current(self):
        Participant.objects.create(
            zev=self.zev, user=self.other, first_name="F", last_name="Future", valid_from=TODAY + timedelta(days=30),
        )
        self.assertEqual(access.participant_zev_ids(self.other), {self.zev.pk})

    def test_lookups_are_memoised_per_request_user(self):
        user = self.owner
        access.invalidate(user)
        with CaptureQueriesContext(connection) as queries:
            for _ in range(3):
                access.can_manage(user, self.zev)
                access.can_view(user, self.zev)
                access.viewable_zev_ids(user)
        # One for the grants, one for the issuer/representative roles.
        self.assertEqual(len(queries), 2)

    def test_is_last_manager(self):
        owner_grant = ZevAccessGrant.objects.get(zev=self.zev, user=self.owner)
        self.assertTrue(access.is_last_manager(owner_grant))
        self.grant(self.other, role=MANAGER)
        self.assertFalse(access.is_last_manager(owner_grant))
        self.assertFalse(access.is_last_manager(self.grant(make_user("ga_v2", UserRole.USER))))


class ManagerAvailabilityTests(GrantTestCase):
    """Only an active account counts as a manager; an unaccepted invitation cannot act."""

    def setUp(self):
        super().setUp()
        self.owner_grant = ZevAccessGrant.objects.get(zev=self.zev, user=self.owner)

    def inactive_manager(self, username="ga_inactive", **window):
        user = make_user(username, UserRole.USER)
        user.is_active = False
        user.save(update_fields=["is_active"])
        return self.grant(user, role=MANAGER, **window)

    def test_an_inactive_manager_does_not_let_the_last_manager_leave(self):
        self.inactive_manager()
        self.assertFalse(access.has_manager(self.zev, exclude_grant=self.owner_grant))
        self.assertTrue(access.is_last_manager(self.owner_grant))

    def test_an_inactive_role_manager_does_not_count(self):
        inactive = make_user("ga_inactive_role", UserRole.USER)
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        party = Party.objects.create(zev=self.zev, user=inactive, last_name="Inactive")
        assign_role(self.zev, party, PartyRole.ISSUER, TODAY)
        self.assertEqual(access.role_managers(self.zev)[0][0], inactive)
        self.assertTrue(access.is_last_manager(self.owner_grant))

    def test_an_active_replacement_lets_the_first_manager_leave(self):
        self.grant(make_user("ga_replacement", UserRole.USER), role=MANAGER)
        self.assertFalse(access.is_last_manager(self.owner_grant))

    def test_an_unmanaged_zev_can_drop_its_pending_and_future_manager_grants(self):
        self.owner_grant.delete()
        pending = self.inactive_manager()
        future = self.grant(self.other, role=MANAGER, valid_from=TODAY + timedelta(days=10))
        self.assertFalse(access.is_last_manager(pending))
        self.assertFalse(access.is_last_manager(future))

    def test_keeping_a_manager_blocks_handing_over_to_an_inactive_manager(self):
        self.inactive_manager()
        owner_grant_pk = self.owner_grant.pk
        with self.assertRaises(access.NoManagerLeft):
            with access.keeping_a_manager(self.zev):
                self.owner_grant.delete()
        self.assertTrue(ZevAccessGrant.objects.filter(pk=owner_grant_pk, valid_to=None).exists())


class CreatorGrantTests(GrantTestCase):
    def test_creating_a_zev_makes_its_owner_manager(self):
        grant = ZevAccessGrant.objects.get(zev=self.zev)
        self.assertEqual((grant.user, grant.role, grant.valid_from, grant.valid_to), (self.owner, MANAGER, TODAY, None))

    def test_saving_without_an_owner_change_adds_nothing(self):
        self.zev.name = "Renamed"
        self.zev.save()
        Zev.objects.get(pk=self.zev.pk).save()
        self.assertEqual(ZevAccessGrant.objects.filter(zev=self.zev).count(), 1)

    def test_granting_manager_to_a_viewer_promotes_it(self):
        self.grant(self.other)
        access.grant_manager(self.zev, self.other)
        access.invalidate(self.other)
        self.assertTrue(access.can_manage(self.other, self.zev))
        self.assertEqual(
            ZevAccessGrant.objects.filter(zev=self.zev, user=self.other, valid_to__isnull=True).get().role, MANAGER,
        )

    def test_the_owner_grant_can_be_revoked_afterwards(self):
        # A legal owner may hand management to someone else; the invariant only
        # applies when a ZEV is created or changes owner.
        self.grant(self.other, role=MANAGER)
        access.revoke(ZevAccessGrant.objects.get(zev=self.zev, user=self.owner))
        Zev.objects.get(pk=self.zev.pk).save()
        access.invalidate(self.owner)
        self.assertFalse(access.can_manage(self.owner, self.zev))

    def test_granting_manager_twice_keeps_one_grant(self):
        access.grant_manager(self.zev, self.owner)
        self.assertEqual(ZevAccessGrant.objects.filter(zev=self.zev, user=self.owner).count(), 1)

    def test_transfer_import_makes_the_importer_manager(self):
        from zev.test_transfer import build_populated_zev, export_to_bytes
        from zev.transfer.importer import import_archive

        source = build_populated_zev(self.owner, name="Exported", meter_prefix="GAEXP")
        raw = export_to_bytes(source)
        importer = make_user("ga_importer", UserRole.USER)
        # Meter ids are unique across the instance, so the exported ZEV goes
        # first (its invoices protect it from deletion).
        Credit.objects.filter(zev=source).delete()
        Invoice.objects.filter(zev=source).delete()
        Zev.objects.filter(pk=source.pk).delete()

        result = import_archive(io.BytesIO(raw), owner=importer, sections=None, name_override="Imported")
        access.invalidate(importer)
        self.assertTrue(access.can_manage(importer, result["zev_id"]))


class GrantMigrationTests(TransactionTestCase):
    """0031 gives every existing ZEV's owner a manager grant, starting the day it was created."""

    def setUp(self):
        # Start from the latest schema: a plan that moves one app back while
        # another must move forward is refused, whatever an earlier test left.
        self.tearDown()

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_migration_grants_every_owner(self):
        owner = make_user("mig_owner", UserRole.USER)
        old = self.migrate([("zev", "0030_meteringpoint_has_behind_meter_generation")])
        OldZev = old.get_model("zev", "Zev")
        zevs = [
            OldZev.objects.create(name=f"Mig {n}", owner_id=owner.pk, zev_type="vzev", invoice_prefix="M",
                                  start_date=date(2030, 1, 1))
            for n in range(2)
        ]
        new = self.migrate([("zev", "0031_zev_access_grant")])
        grants = new.get_model("zev", "ZevAccessGrant").objects.filter(zev_id__in=[zev.pk for zev in zevs])
        self.assertEqual(grants.count(), 2)
        for grant in grants:
            self.assertEqual((grant.user_id, grant.role, grant.valid_to), (owner.pk, MANAGER, None))
            # The creation day, not a start_date in the future.
            self.assertLessEqual(grant.valid_from, date.today())
