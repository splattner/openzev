"""Recovery credentials across upgrades, transaction failures and competing requests."""

from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.db import connection, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.helpers import authenticate, make_user
from testing.migrations import MigrationTestCase
from testing.postgres import blocked_call
from testing.reauth import sensitive, verify

from . import mfa
from .api_keys import hash_secret
from .models import MfaRecoveryCode, TotpDevice, User, UserRole
from .throttling import MfaSetupThrottle


class RecoveryUpgradeTests(MigrationTestCase):
    def test_rollback_can_retire_selected_lists_on_the_previous_schema(self):
        apps = self.migrate([("accounts", "0032_appsettings_map_and_privacy")])
        users = apps.get_model("accounts", "User").objects
        codes = apps.get_model("accounts", "MfaRecoveryCode").objects
        devices = apps.get_model("accounts", "TotpDevice").objects
        owner = users.create(username="owner")
        other = users.create(username="other")
        device = devices.create(user=owner, confirmed_at=timezone.now(), secret_encrypted=b"unused")
        codes.create(user=owner, code_hash=hash_secret("1234567890"))
        spent = codes.create(user=owner, code_hash=hash_secret("0123456789"), used_at=timezone.now())
        kept = codes.create(user=other, code_hash=hash_secret("1234567890"))

        # Same operation as the isolated rollback in the maintenance guide.
        ids = [owner.pk]
        rows = codes.filter(user_id__in=ids, used_at__isnull=True)
        self.assertEqual(rows.delete()[0], 1)
        self.assertEqual(set(codes.values_list("pk", flat=True)), {spent.pk, kept.pk})
        self.assertTrue(devices.filter(pk=device.pk).exists())

    def test_wrapping_is_resumable_and_preserves_existing_printouts_and_origin(self):
        before = [("accounts", "0032_appsettings_map_and_privacy")]
        apps = self.migrate(before)
        accounts = apps.get_model("accounts", "User").objects
        codes = apps.get_model("accounts", "MfaRecoveryCode").objects
        owner = accounts.create(username="owner")
        other = accounts.create(username="other")
        digest = hash_secret("a1b2c3d4e5")
        original = codes.create(user=owner, code_hash=digest, from_participant_link=True)
        spent = codes.create(user=owner, code_hash=hash_secret("0123456789"), used_at=timezone.now())
        codes.create(user=other, code_hash=digest)

        # Simulate a stopped upgrade after the first active row was committed.
        migration = import_module("accounts.migrations.0036_wrap_recovery_codes")
        with patch.object(migration, "make_password", side_effect=[make_password(digest), RuntimeError("stopped")]):
            with self.assertRaisesRegex(RuntimeError, "stopped"):
                self.migrate_to_latest()
        partial = MfaRecoveryCode.objects.get(code_hash__contains="$")
        self.migrate_to_latest()
        self.assertEqual(MfaRecoveryCode.objects.get(pk=partial.pk).code_hash, partial.code_hash)
        migrated = MfaRecoveryCode.objects.get(pk=original.pk)
        self.assertEqual(migrated.slot, 0)
        self.assertEqual(migrated.created_at, original.created_at)
        self.assertTrue(migrated.from_participant_link)
        self.assertTrue(check_password(digest, migrated.code_hash))
        self.assertNotIn(digest, migrated.code_hash)
        self.assertNotEqual(migrated.code_hash, MfaRecoveryCode.objects.get(user_id=other.pk).code_hash)
        used = MfaRecoveryCode.objects.get(pk=spent.pk)
        self.assertEqual(used.used_at, spent.used_at)
        self.assertEqual(used.code_hash, "")
        self.assertFalse(mfa.verify_mfa_code(migrated.user, "01234-56789")[0])
        self.assertTrue(mfa.verify_mfa_code(migrated.user, "a1b2c-3d4e5")[0])
        self.assertFalse(mfa.verify_mfa_code(migrated.user, "a1b2c3d4e5")[0])
        with self.assertRaises(IrreversibleError):
            self.migrate(before)


def enrolled_user():
    user = make_user("recovery_user")
    TotpDevice.objects.create(user=user, confirmed_at=timezone.now(), secret_encrypted=b"unused")
    return user


def redeem(user, code):
    return APIClient().post("/api/v1/auth/token/mfa/", {
        "mfa_token": mfa.issue_challenge(user), "code": code,
    }, format="json")


class RecoveryRollbackTests(TestCase):
    @patch.object(MfaSetupThrottle, "THROTTLE_RATES", {"mfa_setup": "1/hour"})
    def test_setup_routes_share_a_budget_separate_from_sign_in(self):
        cache.clear()
        self.addCleanup(cache.clear)
        user = enrolled_user()
        client = APIClient()
        authenticate(client, user)
        regenerate = "/api/v1/auth/me/mfa/recovery-codes/"
        charged = (regenerate, "/api/v1/auth/me/mfa/totp/confirm/", "/api/v1/auth/me/passkeys/register/complete/")
        for url in charged:
            self.assertEqual(client.options(url).status_code, 200)
        issued = sensitive(client, regenerate, code=mfa.issue_recovery_codes(user)[0])
        self.assertEqual(issued.status_code, 200)
        with patch("accounts.mfa.make_password") as encode:
            for url in charged:
                response = client.post(url)
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.data["code"], "throttled")
                self.assertEqual(response.data["params"]["wait_seconds"], int(response["Retry-After"]))
                self.assertEqual(client.options(url).status_code, 200)
            encode.assert_not_called()
        self.assertEqual(redeem(user, issued.data["recovery_codes"][0]).status_code, 200)
        removed = sensitive(client, "/api/v1/auth/me/mfa/totp/", method="delete", code=issued.data["recovery_codes"][1])
        self.assertEqual(removed.status_code, 204)
        authenticate(client, make_user("other_recovery_user"))
        self.assertEqual(client.post(regenerate).status_code, 400)

    def test_sign_in_failure_does_not_spend_the_code(self):
        user = enrolled_user()
        code = mfa.issue_recovery_codes(user)[0]
        with patch("accounts.views.record_audit_event", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            redeem(user, code)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())
        self.assertEqual(redeem(user, code).status_code, 200)

    def test_rotation_retires_old_printouts_and_preserves_origin(self):
        user = enrolled_user()
        user.mfa_recovery_codes.create(slot=0, code_hash=make_password(hash_secret("123456abcd")))
        client = APIClient()
        authenticate(client, user)
        self.assertTrue(client.get("/api/v1/auth/me/mfa/").data["has_legacy_recovery_codes"])
        codes = mfa.issue_recovery_codes(user, participant_link=True)
        self.assertFalse(client.get("/api/v1/auth/me/mfa/").data["has_legacy_recovery_codes"])
        self.assertFalse(mfa.verify_mfa_code(user, "12345-6abcd")[0])
        self.assertEqual(user.mfa_recovery_codes.filter(from_participant_link=True).count(), 10)
        self.assertTrue(mfa.verify_mfa_code(user, codes[0])[0])


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
class RecoveryConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = enrolled_user()
        self.code = mfa.issue_recovery_codes(self.user)[0]

    def start_waiting_login(self, pool):
        return blocked_call(pool, lambda: redeem(self.user, self.code), 'FROM "accounts_user"')

    def test_competing_logins_mint_only_one_session(self):
        with ThreadPoolExecutor(1) as pool:
            with transaction.atomic():
                User.objects.locked().get(pk=self.user.pk)
                pending = self.start_waiting_login(pool)
                first = redeem(self.user, self.code)
            second = pending.result(timeout=15)
        self.assertEqual(first.status_code, 200)
        self.assertIn("openzev_access", first.cookies)
        self.assertEqual(second.status_code, 400)
        self.assertNotIn("openzev_access", second.cookies)
        self.assertEqual(AuditEvent.objects.filter(action_type="auth.mfa.recovery_used").count(), 1)

    def test_login_waiting_for_rotation_rejects_the_old_set(self):
        with ThreadPoolExecutor(1) as pool:
            with transaction.atomic():
                User.objects.locked().get(pk=self.user.pk)
                login = self.start_waiting_login(pool)
                replacement = mfa.issue_recovery_codes(self.user)
            self.assertEqual(login.result(timeout=15).status_code, 400)
        self.assertEqual(redeem(self.user, replacement[0]).status_code, 200)

    def test_admin_reset_waits_for_regeneration_and_removes_the_new_set(self):
        client = APIClient()
        authenticate(client, make_user("reset_admin", UserRole.ADMIN))
        url = f"/api/v1/auth/users/{self.user.pk}/mfa/"
        challenge = client.delete(url)
        self.assertEqual(challenge.status_code, 403)
        proof = verify(client, challenge.data["params"]["challenge"]).data["proof"]
        with ThreadPoolExecutor(1) as pool:
            with transaction.atomic():
                User.objects.locked().get(pk=self.user.pk)
                pending = blocked_call(
                    pool, lambda: client.delete(url, HTTP_X_REAUTH_TOKEN=proof), 'FROM "accounts_user"',
                )
                mfa.issue_recovery_codes(self.user)
            self.assertEqual(pending.result(timeout=15).status_code, 200)
        self.assertFalse(self.user.mfa_recovery_codes.exists())
        self.assertFalse(mfa.has_totp(self.user))
