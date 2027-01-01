"""Cover TOTP enrolment, two-step login and alternative sign-in methods.

``OAuthMfaClaimTests`` in ``test_oauth.py`` exercises provider claims. Here
the default OAuth exchange must not trigger a second challenge.
"""

import json
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock
from unittest.mock import patch

import pyotp
from cryptography.fernet import Fernet
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.test.utils import override_settings
from rest_framework.request import Request
from testing.reauth import sensitive
from rest_framework.test import APIClient, APIRequestFactory

from audit.models import AuditEvent, AuditEventStatus
from config.logging import SafeFormatter
from testing.factories import ParticipantFactory
from testing.helpers import authenticate as auth, bind_oauth_exchange, make_user

from .mfa import LocalMfa, verify_mfa_code
from .models import EmailVerificationToken, MfaRecoveryCode, OAuthExchangeCode, TotpDevice, User, UserRole
from .sign_in import SignInMethod, complete_sign_in
from .throttling import AuthMfaThrottle

TOKEN_URL = "/api/v1/auth/token/"
MFA_URL = "/api/v1/auth/token/mfa/"
MFA_STATUS_URL = "/api/v1/auth/me/mfa/"
TOTP_DEVICE_URL = "/api/v1/auth/me/mfa/totp/"
TOTP_CONFIRM_URL = "/api/v1/auth/me/mfa/totp/confirm/"
RECOVERY_CODES_URL = "/api/v1/auth/me/mfa/recovery-codes/"

TEST_KEY = Fernet.generate_key().decode()

# A fixed instant, not real time: pyotp.TOTP(secret).now() is real-clock and
# a fast test suite can easily call it twice inside the same 30-second step,
# which TotpDevice's own replay protection then (correctly) rejects — a test
# bug that looks exactly like a product bug. Stepping through fixed,
# explicitly-numbered TOTP intervals makes every code in this file
# deterministic and lets a genuine replay test reuse a step on purpose.
BASE_TIME = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)


@contextmanager
def totp_step(secret: str, step: int):
    """Patch the clock to TOTP interval ``step`` past BASE_TIME and yield the
    code valid at that instant. ``accounts.models.timezone.now`` is what
    TotpDevice._matching_step actually calls, so patching it here is what
    makes the device agree with the code this yields."""
    when = BASE_TIME + timedelta(seconds=30 * step)
    with patch("accounts.models.timezone.now", return_value=when):
        yield pyotp.TOTP(secret).at(when)


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY])
class TotpEnrolmentTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user("totp_enrol_user", UserRole.USER)
        auth(self.client, self.user)

    def test_begin_enrolment_creates_unconfirmed_device(self):
        resp = sensitive(self.client, TOTP_DEVICE_URL)

        self.assertEqual(resp.status_code, 200)
        self.assertIn("provisioning_uri", resp.data)
        self.assertIn("no-store", resp["Cache-Control"])
        self.assertIn("secret", resp.data)
        self.assertIn("qr_svg", resp.data)
        device = TotpDevice.objects.get(user=self.user)
        self.assertIsNone(device.confirmed_at)

    def test_unconfirmed_device_does_not_gate_login(self):
        sensitive(self.client, TOTP_DEVICE_URL)

        resp = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("mfa_required", resp.data)

    def test_confirm_with_valid_code_activates_and_issues_recovery_codes(self):
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        code = pyotp.TOTP(begin.data["secret"]).now()

        resp = self.client.post(TOTP_CONFIRM_URL, {"code": code})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data["recovery_codes"]), 10)
        self.assertIn("no-store", resp["Cache-Control"])
        device = TotpDevice.objects.get(user=self.user)
        self.assertIsNotNone(device.confirmed_at)
        self.assertEqual(MfaRecoveryCode.objects.filter(user=self.user).count(), 10)

    def test_confirm_with_invalid_code_is_refused(self):
        sensitive(self.client, TOTP_DEVICE_URL)

        resp = self.client.post(TOTP_CONFIRM_URL, {"code": "000000"})

        self.assertEqual(resp.status_code, 400)
        device = TotpDevice.objects.get(user=self.user)
        self.assertIsNone(device.confirmed_at)

    def test_begin_replaces_an_existing_unconfirmed_device(self):
        sensitive(self.client, TOTP_DEVICE_URL)
        sensitive(self.client, TOTP_DEVICE_URL)

        self.assertEqual(TotpDevice.objects.filter(user=self.user).count(), 1)

    def test_begin_refused_once_a_device_is_active(self):
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        code = pyotp.TOTP(begin.data["secret"]).now()
        self.client.post(TOTP_CONFIRM_URL, {"code": code})

        resp = sensitive(self.client, TOTP_DEVICE_URL)

        self.assertEqual(resp.status_code, 409)

    def test_secret_is_never_serialized_after_enrolment(self):
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        code = pyotp.TOTP(begin.data["secret"]).now()
        self.client.post(TOTP_CONFIRM_URL, {"code": code})

        resp = self.client.get(MFA_STATUS_URL)

        self.assertNotIn("secret", resp.data["totp"])
        self.assertEqual(set(resp.data["totp"]), {"id", "confirmed_at", "created_at"})

    @override_settings(MFA_ENCRYPTION_KEYS=[])
    def test_enrolment_refused_when_encryption_key_unset(self):
        resp = sensitive(self.client, TOTP_DEVICE_URL)

        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data["code"], "totp_not_configured")
        self.assertIn("MFA_ENCRYPTION_KEYS", resp.data["detail"])
        self.assertFalse(TotpDevice.objects.filter(user=self.user).exists())

    def test_delete_removes_the_device_and_recovery_codes(self):
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        code = pyotp.TOTP(begin.data["secret"]).now()
        codes = self.client.post(TOTP_CONFIRM_URL, {"code": code}).data["recovery_codes"]

        resp = sensitive(self.client, TOTP_DEVICE_URL, method="delete", code=codes[0])

        self.assertEqual(resp.status_code, 204)
        self.assertFalse(TotpDevice.objects.filter(user=self.user).exists())
        self.assertFalse(MfaRecoveryCode.objects.filter(user=self.user).exists())

    def test_delete_without_a_device_is_404(self):
        resp = self.client.delete(TOTP_DEVICE_URL)

        self.assertEqual(resp.status_code, 404)

    def test_regenerate_recovery_codes_invalidates_the_old_set(self):
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        code = pyotp.TOTP(begin.data["secret"]).now()
        first = self.client.post(TOTP_CONFIRM_URL, {"code": code}).data["recovery_codes"]

        resp = sensitive(self.client, RECOVERY_CODES_URL, code=first[0])

        self.assertEqual(resp.status_code, 200)
        second = resp.data["recovery_codes"]
        self.assertEqual(len(second), 10)
        self.assertIn("no-store", resp["Cache-Control"])
        self.assertTrue(set(first).isdisjoint(second))
        self.assertEqual(MfaRecoveryCode.objects.filter(user=self.user).count(), 10)
        self.assertFalse(verify_mfa_code(self.user, first[0])[0])
        self.assertTrue(verify_mfa_code(self.user, second[0])[0])

    def test_regenerate_refused_without_an_active_device(self):
        resp = self.client.post(RECOVERY_CODES_URL)

        self.assertEqual(resp.status_code, 400)

    def test_status_reports_no_device_as_null(self):
        resp = self.client.get(MFA_STATUS_URL)

        self.assertIsNone(resp.data["totp"])
        self.assertEqual(resp.data["passkeys"], [])
        self.assertEqual(resp.data["recovery_codes_remaining"], 0)
        self.assertFalse(resp.data["required"])
        self.assertIsNone(resp.data["grace_until"])

    def test_an_api_key_cannot_reach_any_mfa_endpoint(self):
        """ACCOUNTS_API_KEY_ALLOWLIST is default-deny; these routes were
        never added to it. A key must not be able to manage or bypass its
        owner's own second factor."""
        from .api_keys import generate_key
        from .models import ApiKey

        full_key, prefix, hashed = generate_key()
        ApiKey.objects.create(user=self.user, name="k", prefix=prefix, hashed_key=hashed)
        key_client = APIClient()
        key_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {full_key}")

        self.assertEqual(key_client.get(MFA_STATUS_URL).status_code, 403)
        self.assertEqual(key_client.post(TOTP_DEVICE_URL).status_code, 403)


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY])
class TotpLoginTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user("totp_login_user", UserRole.USER)
        auth(self.client, self.user)
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        self.secret = begin.data["secret"]
        with totp_step(self.secret, 0) as code:
            confirm = self.client.post(TOTP_CONFIRM_URL, {"code": code})
        self.recovery_codes = confirm.data["recovery_codes"]
        self.client.credentials()  # drop the bearer header; log in for real below

    def test_password_login_returns_a_challenge_not_a_session(self):
        # A token minted and discarded would also leave the response cookie-free.
        with patch("accounts.jwt_utils.RefreshToken.for_user") as mint:
            resp = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")

        mint.assert_not_called()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["mfa_required"])
        self.assertEqual(resp.data["methods"], ["totp", "recovery_code"])
        self.assertNotIn("openzev_access", resp.cookies)
        self.assertNotIn("openzev_refresh", resp.cookies)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())

    def test_challenge_exchange_sets_cookies_and_audits(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        mfa_token = challenge.data["mfa_token"]

        with totp_step(self.secret, 1) as code:
            resp = self.client.post(MFA_URL, {"mfa_token": mfa_token, "code": code}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("openzev_access", resp.cookies)
        self.assertIn("openzev_refresh", resp.cookies)
        event = AuditEvent.objects.get(action_type="auth.login")
        self.assertEqual(event.metadata_json["method"], "password+totp")
        self.assertEqual(event.actor_user_id, self.user.pk)

    def test_expired_challenge_is_refused(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        mfa_token = challenge.data["mfa_token"]

        with patch("accounts.mfa.MFA_CHALLENGE_TTL", timedelta(seconds=-1)), totp_step(self.secret, 2) as code:
            resp = self.client.post(MFA_URL, {"mfa_token": mfa_token, "code": code}, format="json")

        self.assertEqual(resp.status_code, 400)
        event = AuditEvent.objects.get(action_type="auth.mfa.challenge_failed")
        self.assertEqual(event.status, AuditEventStatus.FAILED)
        self.assertEqual(event.metadata_json["reason"], "expired_challenge")

    def test_replayed_code_is_refused(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        mfa_token = challenge.data["mfa_token"]
        with totp_step(self.secret, 3) as code:
            self.assertEqual(self.client.post(MFA_URL, {"mfa_token": mfa_token, "code": code}, format="json").status_code, 200)

            # A fresh challenge (the first is not single-use — §5.1), same
            # step deliberately reused: this is what makes it a replay.
            challenge2 = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
            resp = self.client.post(MFA_URL, {"mfa_token": challenge2.data["mfa_token"], "code": code}, format="json")

        self.assertEqual(resp.status_code, 400)
        event = AuditEvent.objects.filter(action_type="auth.mfa.challenge_failed").latest("created_at")
        self.assertEqual(event.metadata_json["reason"], "replayed_code")

    def test_recovery_code_completes_the_challenge_once(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        recovery_code = self.recovery_codes[0]

        first = self.client.post(MFA_URL, {"mfa_token": challenge.data["mfa_token"], "code": recovery_code}, format="json")
        self.assertEqual(first.status_code, 200)
        used_event = AuditEvent.objects.get(action_type="auth.mfa.recovery_used")
        self.assertEqual(used_event.metadata_json["remaining"], 9)

        challenge2 = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        second = self.client.post(MFA_URL, {"mfa_token": challenge2.data["mfa_token"], "code": recovery_code}, format="json")
        self.assertEqual(second.status_code, 400)

    def test_a_code_with_a_lone_surrogate_is_refused_and_audited(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        body = json.dumps({"mfa_token": challenge.data["mfa_token"], "code": "\ud800"})

        resp = self.client.post(MFA_URL, body, content_type="application/json")

        self.assertEqual(resp.status_code, 400)
        event = AuditEvent.objects.get(action_type="auth.mfa.challenge_failed")
        self.assertEqual(event.metadata_json["reason"], "invalid_code")

    def test_account_without_a_factor_is_unaffected(self):
        plain_user = make_user("totp_login_plain", UserRole.USER)

        resp = self.client.post(TOKEN_URL, {"username": plain_user.username, "password": "pass1234"}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("mfa_required", resp.data)
        self.assertIn("openzev_access", resp.cookies)

    def test_challenge_token_cannot_authenticate_a_request(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        mfa_token = challenge.data["mfa_token"]

        bare_client = APIClient()
        bare_client.credentials(HTTP_AUTHORIZATION=f"Bearer {mfa_token}")
        resp = bare_client.get(MFA_STATUS_URL)

        self.assertEqual(resp.status_code, 401)


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY])
class UnreadableTotpSecretTests(TestCase):
    """A TOTP secret the configured keys cannot open is reported as such, never as a wrong code."""

    CAUSES = {
        "mfa_key_missing": [],
        "mfa_key_mismatch": [Fernet.generate_key().decode()],
        "mfa_key_invalid": ["malformed", TEST_KEY],
    }

    def setUp(self):
        self.client = APIClient()
        self.user = make_user("unreadable_totp_user", UserRole.USER)
        auth(self.client, self.user)
        self.secret = sensitive(self.client, TOTP_DEVICE_URL).data["secret"]

    def assert_reported(self, response, logs, *, code, cause):
        self.assertEqual(response.status_code, 503)
        self.assertEqual(set(response.data), {"code", "detail"})
        self.assertEqual(response.data["code"], code)
        self.assert_logged(logs, "Could not read authenticator secret", cause)

    def assert_logged(self, logs, message, cause):
        [record] = logs.records
        line = json.loads(SafeFormatter("json").format(record))
        self.assertEqual(line["message"], message)
        self.assertEqual(line["error"], {"code": cause})

    def test_sign_in_names_the_problem_and_still_takes_a_recovery_code(self):
        with totp_step(self.secret, 0) as code:
            recovery_codes = self.client.post(TOTP_CONFIRM_URL, {"code": code}).data["recovery_codes"]
        for step, (cause, keys) in enumerate(self.CAUSES.items(), start=1):
            with self.subTest(cause=cause), override_settings(MFA_ENCRYPTION_KEYS=keys):
                client = APIClient()
                challenge = client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
                mfa_token = challenge.data["mfa_token"]

                with totp_step(self.secret, step) as code, self.assertLogs("accounts.models", "ERROR") as logs:
                    refused = client.post(MFA_URL, {"mfa_token": mfa_token, "code": code}, format="json")

                self.assert_reported(refused, logs, code="totp_unavailable", cause=cause)
                self.assertNotIn("openzev_access", refused.cookies)
                event = AuditEvent.objects.filter(action_type="auth.mfa.challenge_failed").latest("created_at")
                self.assertEqual(event.status, AuditEventStatus.FAILED)
                self.assertEqual(event.target_id, str(self.user.pk))
                self.assertEqual(event.metadata_json, {"reason": cause})

                recovered = client.post(MFA_URL, {"mfa_token": mfa_token, "code": recovery_codes[step]}, format="json")
                self.assertEqual(recovered.status_code, 200)
                self.assertIn("openzev_access", recovered.cookies)

    @override_settings(MFA_ENCRYPTION_KEYS=[])
    def test_a_request_without_a_valid_challenge_learns_nothing(self):
        resp = APIClient().post(MFA_URL, {"mfa_token": "forged", "code": "123456"}, format="json")

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data, {"detail": "Invalid or expired code."})

    def test_enrolment_confirmation_names_the_problem(self):
        for step, (cause, keys) in enumerate(self.CAUSES.items()):
            with self.subTest(cause=cause), override_settings(MFA_ENCRYPTION_KEYS=keys):
                with totp_step(self.secret, step) as code, self.assertLogs("accounts.models", "ERROR") as logs:
                    resp = self.client.post(TOTP_CONFIRM_URL, {"code": code})

                self.assert_reported(resp, logs, code="totp_setup_unavailable", cause=cause)
                self.assertIsNone(TotpDevice.objects.get(user=self.user).confirmed_at)
                self.assertFalse(MfaRecoveryCode.objects.filter(user=self.user).exists())

    @override_settings(MFA_ENCRYPTION_KEYS=CAUSES["mfa_key_invalid"])
    def test_enrolment_is_refused_with_a_malformed_key(self):
        with self.assertLogs("accounts.views", "ERROR") as logs:
            resp = sensitive(self.client, TOTP_DEVICE_URL)

        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.data["code"], "totp_not_configured")
        self.assertIn("MFA_ENCRYPTION_KEYS", resp.data["detail"])
        self.assert_logged(logs, "Could not start authenticator setup", "mfa_key_invalid")


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY])
class MfaDoorTests(TestCase):
    """One test per door in spec §5.4, except door 4 (OAuth's opt-in amr
    check), which lives in test_oauth.py's OAuthMfaClaimTests alongside the
    fixtures it needs. ``test_oauth_does_not_double_challenge`` here covers
    door 4's *default*."""

    def setUp(self):
        self.client = APIClient()
        self.user = make_user("door_user", UserRole.USER)
        auth(self.client, self.user)
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        self.secret = begin.data["secret"]
        self.client.post(TOTP_CONFIRM_URL, {"code": pyotp.TOTP(self.secret).now()})
        self.client.credentials()

    def test_magic_link_challenges_an_account_with_a_factor(self):
        from accounts import magic_links

        token = magic_links.issue(self.user)

        resp = self.client.post("/api/v1/public/magic-link/consume/", {"token": token.token}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["mfa_required"])
        self.assertNotIn("openzev_access", resp.cookies)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())
        self.assertTrue(AuditEvent.objects.filter(action_type="invoice_link.magic_link_consumed").exists())

    def test_onboarding_link_challenges_an_account_with_a_factor(self):
        from zev import onboarding

        participant = ParticipantFactory(user=self.user)
        link = onboarding.get_or_create_for_participant(participant)

        resp = self.client.post(
            "/api/v1/public/onboarding/consume/",
            {"prefix": link.prefix, "s": link.secret}, format="json",
        )

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["mfa_required"])
        self.assertNotIn("openzev_access", resp.cookies)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())
        self.assertTrue(AuditEvent.objects.filter(action_type="participant_onboarding.consumed").exists())

    def test_oauth_does_not_double_challenge(self):
        """Door 4's default: the IdP owns authentication, so a session mints
        directly even though the account has a local TOTP factor."""
        exchange = OAuthExchangeCode.objects.create(user=self.user, code=secrets.token_urlsafe(32))
        bind_oauth_exchange(self.client, exchange.code)

        resp = self.client.post("/api/v1/auth/oauth/token-exchange/", {"code": exchange.code}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("mfa_required", resp.data)
        self.assertIn("openzev_access", resp.cookies)
        self.assertIn("openzev_refresh", resp.cookies)
        event = AuditEvent.objects.get(action_type="auth.login", actor_user=self.user)
        self.assertEqual(event.metadata_json["method"], "oauth")

    def test_impersonation_does_not_challenge_the_target(self):
        admin = make_user("door_admin", UserRole.ADMIN)
        admin_client = APIClient()
        auth(admin_client, admin)

        resp = admin_client.post(f"/api/v1/auth/users/{self.user.pk}/impersonate/")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("openzev_access", resp.cookies)

    def test_email_verification_is_unaffected_in_practice(self):
        """An inactive account being verified for the first time cannot yet
        have a factor, but the code path runs the same requires_challenge
        check regardless — this pins that it does not misfire."""
        pending = User.objects.create_user(
            username="door_verify", email="verify@example.com", password="pass1234",
            role=UserRole.USER, is_active=False,
        )
        token = EmailVerificationToken.objects.create(user=pending, token="verify-token-123")

        resp = self.client.post("/api/v1/auth/verify-email/", {"token": token.token}, format="json")

        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("mfa_required", resp.data)
        self.assertIn("openzev_access", resp.cookies)
        self.assertIn("openzev_refresh", resp.cookies)
        event = AuditEvent.objects.get(action_type="auth.login", actor_user=pending)
        self.assertEqual(event.metadata_json["method"], "email_verification")

    def test_email_verification_with_a_factor_only_audits_sign_in_after_mfa(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        token = EmailVerificationToken.objects.create(
            user=self.user, token="verify-with-factor", purpose=EmailVerificationToken.Purpose.INVITATION,
        )

        challenge = self.client.post("/api/v1/auth/verify-email/", {"token": token.token}, format="json")

        self.assertEqual(challenge.status_code, 200)
        self.assertEqual(challenge.data["purpose"], EmailVerificationToken.Purpose.INVITATION)
        self.assertTrue(challenge.data["mfa_required"])
        self.assertNotIn("openzev_access", challenge.cookies)
        self.assertNotIn("openzev_refresh", challenge.cookies)
        self.assertTrue(AuditEvent.objects.filter(action_type="email.verify", actor_user=self.user).exists())
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())

        with patch("accounts.mfa.verify_mfa_code", return_value=(True, LocalMfa.TOTP, None)):
            completed = self.client.post(MFA_URL, {"mfa_token": challenge.data["mfa_token"], "code": "123456"}, format="json")

        self.assertEqual(completed.status_code, 200)
        self.assertIn("openzev_access", completed.cookies)
        self.assertIn("openzev_refresh", completed.cookies)
        event = AuditEvent.objects.get(action_type="auth.login", actor_user=self.user)
        self.assertEqual(event.metadata_json, {
            "method": "email_verification+totp", "first_factor": "email_verification", "second_factor": "totp",
        })


class SignInMfaContractTests(SimpleTestCase):
    def test_invalid_method_proof_and_recovery_combinations_refuse_issuance(self):
        request = Request(APIRequestFactory().post(TOKEN_URL))
        for method, local_mfa, participant_link, password_recovery in (
            ("password", LocalMfa.CHECK, False, False),
            (SignInMethod.PASSWORD, "unknown", False, False),
            (SignInMethod.PASSWORD, LocalMfa.NOT_REQUIRED, False, False),
            (SignInMethod.OAUTH, LocalMfa.CHECK, False, False),
            (SignInMethod.PASSKEY, LocalMfa.TOTP, False, False),
            (SignInMethod.PASSWORD, LocalMfa.TOTP, True, True),
            (SignInMethod.INVOICE_LINK, LocalMfa.CHECK, False, True),
            (SignInMethod.LEGACY_PARTICIPANT_LINK, LocalMfa.CHECK, True, True),
        ):
            with self.subTest(method=method, local_mfa=local_mfa), self.assertRaises(ValueError):
                complete_sign_in(
                    request, User(), method=method, local_mfa=local_mfa,
                    participant_link=participant_link, password_recovery=password_recovery,
                )


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY])
class MfaThrottleTests(TestCase):
    """DRF snapshots THROTTLE_RATES from settings onto the class at import
    time, so override_settings cannot reach it — same reasoning
    test_throttling.py's module docstring already documents for the other
    auth throttles."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = make_user("throttle_user", UserRole.USER)
        auth(self.client, self.user)
        begin = sensitive(self.client, TOTP_DEVICE_URL)
        self.secret = begin.data["secret"]
        with totp_step(self.secret, 0) as code:
            self.client.post(TOTP_CONFIRM_URL, {"code": code})
        self.client.credentials()

    def tearDown(self):
        cache.clear()

    @mock.patch.object(AuthMfaThrottle, "THROTTLE_RATES", {"auth_mfa": "2/hour"})
    def test_budget_is_per_account_not_per_ip(self):
        # Exhaust the budget for THIS account with wrong codes.
        for _ in range(2):
            challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
            self.client.post(MFA_URL, {"mfa_token": challenge.data["mfa_token"], "code": "000000"}, format="json")

        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        throttled = self.client.post(MFA_URL, {"mfa_token": challenge.data["mfa_token"], "code": "000000"}, format="json")
        self.assertEqual(throttled.status_code, 429)
        self.assertEqual(throttled.data["code"], "throttled")
        self.assertEqual(throttled.data["params"], {"wait_seconds": int(throttled["Retry-After"])})

        # A DIFFERENT account, same IP (the same test client), is unaffected —
        # this is the property a per-IP budget would not give us.
        other = make_user("throttle_other", UserRole.USER)
        other_client = APIClient()
        auth(other_client, other)
        other_secret = sensitive(other_client, TOTP_DEVICE_URL).data["secret"]
        with totp_step(other_secret, 0) as code:
            other_client.post(TOTP_CONFIRM_URL, {"code": code})
        other_client.credentials()

        other_challenge = other_client.post(TOKEN_URL, {"username": other.username, "password": "pass1234"}, format="json")
        with totp_step(other_secret, 1) as code:
            resp = other_client.post(MFA_URL, {"mfa_token": other_challenge.data["mfa_token"], "code": code}, format="json")
        self.assertEqual(resp.status_code, 200)

    @mock.patch.object(AuthMfaThrottle, "THROTTLE_RATES", {"auth_mfa": "1/hour"})
    def test_only_json_can_spend_the_account_limit_across_ips(self):
        challenge = self.client.post(TOKEN_URL, {"username": self.user.username, "password": "pass1234"}, format="json")
        token = challenge.data["mfa_token"]

        upload = self.client.post(
            MFA_URL,
            {"mfa_token": SimpleUploadedFile(token, b""), "code": "invalid"},
            format="multipart",
            REMOTE_ADDR="203.0.113.1",
        )
        self.assertEqual(upload.status_code, 415)

        first = self.client.post(
            MFA_URL, {"mfa_token": token, "code": "invalid"}, format="json", REMOTE_ADDR="203.0.113.1",
        )
        self.assertEqual(first.status_code, 400)
        retry = self.client.post(
            MFA_URL, {"mfa_token": token, "code": "invalid"}, format="json", REMOTE_ADDR="203.0.113.2",
        )
        self.assertEqual(retry.status_code, 429)

    def test_malformed_token_falls_back_to_per_ip_throttling(self):
        throttle = AuthMfaThrottle()

        class _FakeRequest:
            data = {"mfa_token": "not-a-real-token"}
            META = {"REMOTE_ADDR": "203.0.113.5"}
            headers = {}

        key = throttle.get_cache_key(_FakeRequest(), None)
        self.assertIn("203.0.113.5", key)

    # Rates are off in test settings, which would skip the throttle's own token lookup.
    @mock.patch.object(AuthMfaThrottle, "THROTTLE_RATES", {"auth_mfa": "2/hour"})
    def test_malformed_requests_are_rejected_and_count_per_ip(self):
        for body, detail in (
            ([1], "Expected a JSON object."),
            ({"mfa_token": [":"], "code": "123456"}, "Invalid or expired code."),
        ):
            with self.subTest(body=body):
                resp = self.client.post(MFA_URL, body, format="json")
                self.assertEqual(resp.status_code, 400)
                self.assertEqual(resp.data, {"detail": detail})

        self.assertEqual(self.client.post(MFA_URL, [1], format="json").status_code, 429)


class MfaImpersonationTests(TestCase):
    """An impersonation session must not enrol a factor for the account it drives."""

    def test_no_factor_can_be_created_while_impersonating(self):
        from .jwt_utils import make_jwt_for_user

        admin = make_user("mfa_imp_admin", UserRole.ADMIN)
        target = make_user("mfa_imp_target", UserRole.USER)
        client = APIClient()
        token = make_jwt_for_user(target, impersonator=(admin.pk, admin.session_version))["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        for path, table in (
            ("/api/v1/auth/me/mfa/totp/", TotpDevice),
            ("/api/v1/auth/me/mfa/recovery-codes/", MfaRecoveryCode),
        ):
            with self.subTest(path=path):
                before = table.objects.count()
                response = client.post(path)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(table.objects.count(), before)
