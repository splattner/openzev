"""TOTP replay protection and recovery codes at the model level."""

from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

import pyotp
from cryptography.fernet import Fernet
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.test import TestCase
from django.test.utils import override_settings
from django.utils import timezone

from testing.helpers import make_user

from . import mfa
from .api_keys import hash_secret
from .models import MfaRecoveryCode, TotpDevice, UserRole

# A fixed 160-bit test key, the same length as a new enrolment.
SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


@override_settings(MFA_ENCRYPTION_KEYS=[Fernet.generate_key().decode()])
class TotpDeviceTests(TestCase):
    def setUp(self):
        self.user = make_user("totp_device_user", UserRole.USER)
        self.device = TotpDevice(user=self.user)
        self.device.set_secret(SECRET)
        self.device.save()

    @staticmethod
    def _code_at(when: datetime) -> str:
        return pyotp.TOTP(SECRET).at(when)

    def test_secret_round_trips_through_the_property(self):
        self.assertEqual(self.device.secret, SECRET)

    def test_unconfirmed_device_reports_inactive(self):
        self.assertIsNone(self.device.confirmed_at)
        self.assertFalse(self.device.is_active)

    def test_confirming_makes_it_active(self):
        self.device.confirmed_at = timezone.now()
        self.device.save()
        self.assertTrue(self.device.is_active)

    def test_valid_code_is_accepted(self):
        now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        with patch("accounts.models.timezone.now", return_value=now):
            self.assertTrue(self.device.verify(self._code_at(now)))

    def test_wrong_code_is_rejected(self):
        now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        real_code = self._code_at(now)
        wrong_code = "000000" if real_code != "000000" else "111111"
        with patch("accounts.models.timezone.now", return_value=now):
            self.assertFalse(self.device.verify(wrong_code))

    def test_a_code_cannot_be_replayed(self):
        now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        code = self._code_at(now)
        with patch("accounts.models.timezone.now", return_value=now):
            self.assertTrue(self.device.verify(code))
            # Same code, still inside its own valid window — must not work twice.
            self.assertFalse(self.device.verify(code))

    def test_a_later_step_is_still_accepted_after_an_earlier_one(self):
        t0 = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        t1 = t0 + timedelta(seconds=30)
        with patch("accounts.models.timezone.now", return_value=t0):
            self.assertTrue(self.device.verify(self._code_at(t0)))
        with patch("accounts.models.timezone.now", return_value=t1):
            self.assertTrue(self.device.verify(self._code_at(t1)))

    def test_rejects_future_steps_and_limits_rollover_grace_to_five_seconds(self):
        now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        code = self._code_at(now)
        with patch("accounts.models.timezone.now", return_value=now - timedelta(microseconds=1)):
            self.assertFalse(self.device.verify(code))
        with patch("accounts.models.timezone.now", return_value=now + timedelta(seconds=35)):
            self.assertFalse(self.device.verify(code))
        with patch("accounts.models.timezone.now", return_value=now + timedelta(seconds=34, microseconds=999999)):
            self.assertTrue(self.device.verify(code))
            self.assertEqual(self.device.last_used_step, pyotp.TOTP(SECRET).timecode(now))
            self.assertEqual(self.device.check_code(code), (False, "replayed_code"))
            self.assertTrue(self.device.verify(self._code_at(now + timedelta(seconds=30))))

    def test_last_used_step_persists_across_instances(self):
        """Replay protection survives a fresh load from the database, not
        just repeated calls on the same in-memory object."""
        now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        code = self._code_at(now)
        with patch("accounts.models.timezone.now", return_value=now):
            self.assertTrue(self.device.verify(code))

        reloaded = TotpDevice.objects.get(pk=self.device.pk)
        with patch("accounts.models.timezone.now", return_value=now):
            self.assertFalse(reloaded.verify(code))


class MfaRecoveryCodeTests(TestCase):
    def setUp(self):
        self.user = make_user("mfa_recovery_user", UserRole.USER)

    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.PBKDF2PasswordHasher"])
    def test_numbered_codes_use_independent_salted_django_password_hashes(self):
        codes = mfa.issue_recovery_codes(self.user)
        rows = list(self.user.mfa_recovery_codes.order_by("slot"))
        self.assertEqual(len(codes), 10)
        self.assertEqual(len({identify_hasher(row.code_hash).decode(row.code_hash)["salt"] for row in rows}), 10)
        for row, code in zip(rows, codes, strict=True):
            self.assertRegex(code, r"^[0-9a-f]{5}(-[0-9a-f]{5}){3}$")
            self.assertEqual(code[:2], f"{row.slot:02d}")
            self.assertTrue(row.code_hash.startswith("pbkdf2_sha256$"))
            self.assertNotIn(code.replace("-", ""), row.code_hash)
        self.assertTrue(check_password(codes[-1].replace("-", ""), rows[-1].code_hash))

    def test_one_check_per_numbered_attempt_and_no_checks_for_malformed_codes(self):
        codes = mfa.issue_recovery_codes(self.user)
        with patch("accounts.mfa.check_password", wraps=check_password) as verify:
            for bad in ("", "x" * 20, "00" + "a" * 18, "11" + "a" * 18, "a" * 10, "-" * 65 + codes[0]):
                self.assertFalse(mfa.verify_mfa_code(self.user, bad)[0])
            verify.assert_not_called()
            self.assertFalse(mfa.verify_mfa_code(self.user, "10" + codes[0][2:])[0])
            self.assertEqual(verify.call_count, 1)
            self.assertTrue(mfa.verify_mfa_code(self.user, codes[-1].upper().replace("-", " "))[0])
            self.assertFalse(mfa.verify_mfa_code(self.user, codes[-1])[0])
            self.assertEqual(verify.call_count, 2)
        spent = self.user.mfa_recovery_codes.get(slot=10)
        self.assertFalse(spent.is_active)
        self.assertEqual(spent.code_hash, "")

    def test_legacy_miss_checks_at_most_one_list(self):
        # Even an oversized imported list must not multiply verification work.
        MfaRecoveryCode.objects.bulk_create([
            MfaRecoveryCode(user=self.user, slot=0, code_hash=make_password(hash_secret(f"{index:010x}")))
            for index in range(12)
        ])
        with patch("accounts.mfa.check_password", wraps=check_password) as verify:
            self.assertFalse(mfa.verify_mfa_code(self.user, "fffff-fffff")[0])
        self.assertEqual(verify.call_count, mfa.RECOVERY_CODE_COUNT)

    def test_only_the_owner_can_spend_a_code_even_after_server_key_rotation(self):
        other = make_user("other_mfa_user")
        mfa.issue_recovery_codes(other)
        codes = mfa.issue_recovery_codes(self.user)
        with override_settings(SECRET_KEY="other", MFA_ENCRYPTION_KEYS=[]):
            self.assertFalse(mfa.verify_mfa_code(other, codes[0])[0])
            self.assertTrue(mfa.verify_mfa_code(self.user, codes[0].replace("-", ""))[0])

    def test_failed_replacement_leaves_the_previous_set_usable(self):
        original = mfa.issue_recovery_codes(self.user)
        with patch.object(MfaRecoveryCode.objects, "bulk_create", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            mfa.issue_recovery_codes(self.user)
        self.assertTrue(mfa.verify_mfa_code(self.user, original[0])[0])
