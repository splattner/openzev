"""A browser session can ask for verification but cannot itself authorize a new credential."""

import time
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pyotp
from cryptography.fernet import Fernet
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.helpers import authenticate, make_user
from testing.passkeys import (
    ORIGIN, REGISTER_BEGIN_URL, REGISTER_COMPLETE_URL, RP_ID, SoftAuthenticator, register_passkey, sign_in_with,
)
from testing.reauth import REAUTH, sensitive, verify

from . import reauth
from .jwt_utils import make_jwt_for_user
from .models import ApiKey, SocialAccount, TotpDevice, User, UserRole
from .session_revocation import revoke_sessions
from .test_api_keys import create_api_key
from .test_oauth import fake_provider_http, make_provider, redirect_state

ME = "/api/v1/auth/me/"
KEYS = ME + "api-keys/"
TOTP = ME + "mfa/totp/"
CODES = ME + "mfa/recovery-codes/"
INITIAL = ME + "set-initial-password/"
LINK = "/api/v1/auth/oauth/link/testidp/"
KEY = {"name": "Cooling"}
PASSWORD = {"new_password": "New-local-password-42!"}


@override_settings(MFA_ENCRYPTION_KEYS=[Fernet.generate_key().decode()], WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
class ReauthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("sensitive")
        self.client = APIClient()
        authenticate(self.client, self.user)

    def challenge(self, url=KEYS, data=KEY):
        response = self.client.post(url, data, format="json")
        self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(response.data["code"], "reauth_required")
        return response.data["params"]["challenge"]

    def proof(self):
        return verify(self.client, self.challenge()).data["proof"]

    def issue(self, token, client=None):
        return (client or self.client).post(KEYS, KEY, format="json", HTTP_X_REAUTH_TOKEN=token)

    def test_password_check_has_no_session_side_effects_and_authorizes_only_one_operation(self):
        challenge = self.challenge()
        self.assertEqual(verify(self.client, challenge, password="wrong").status_code, 400)
        self.assertFalse(ApiKey.objects.exists())
        self.assertFalse(mail.outbox)
        verified = verify(self.client, challenge)
        self.assertEqual(verified.status_code, 200)
        self.assertFalse(verified.cookies)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.last_login)
        proof = verified.data["proof"]
        self.assertEqual(self.client.post(TOTP, HTTP_X_REAUTH_TOKEN=proof).status_code, 403)
        self.assertFalse(TotpDevice.objects.exists())
        with self.captureOnCommitCallbacks(execute=True):
            created = self.issue(proof)
            self.assertFalse(mail.outbox)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.issue(proof).status_code, 403)
        self.assertEqual(ApiKey.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn(KEY["name"], mail.outbox[0].body)
        self.assertNotIn(created.data["key"], mail.outbox[0].body)
        events = str(list(AuditEvent.objects.values_list("summary", "metadata_json")))
        for secret in (proof, challenge, "pass1234", created.data["key"]):
            self.assertNotIn(secret, events)
            self.assertNotIn(secret, mail.outbox[0].body)

    def test_same_account_different_session_and_different_account_are_refused(self):
        challenge = self.challenge()
        proof = verify(self.client, challenge).data["proof"]
        other = APIClient()
        for account in (self.user, make_user("different")):
            authenticate(other, account)
            self.assertEqual(verify(other, challenge).status_code, 403)
            self.assertEqual(self.issue(proof, other).status_code, 403)
        self.assertEqual(self.issue(proof).status_code, 201)

    def test_expiry_revocation_and_refresh_cannot_restore_proof(self):
        client = APIClient()
        tokens = make_jwt_for_user(self.user)
        client.cookies["openzev_access"] = tokens["access"]
        client.cookies["openzev_refresh"] = tokens["refresh"]
        proof = self.proof()
        with patch("accounts.reauth.timezone.now", return_value=timezone.now() + timedelta(minutes=6)):
            self.assertEqual(self.issue(proof).status_code, 403)
        challenge = client.post(KEYS, KEY).data["params"]["challenge"]
        before_refresh = verify(client, challenge).data["proof"]
        self.assertEqual(client.post("/api/v1/auth/token/refresh/").status_code, 200)
        self.assertEqual(self.issue(before_refresh, client).status_code, 403)
        proof = self.proof()
        revoke_sessions(self.user)
        self.assertEqual(self.issue(proof).status_code, 401)
        authenticate(self.client, self.user)
        self.assertEqual(self.issue(proof).status_code, 403)
        self.assertFalse(ApiKey.objects.exists())

    def test_pending_setup_impersonation_api_key_and_cookie_without_csrf_are_refused(self):
        challenge = self.challenge()
        admin = make_user("operator", UserRole.ADMIN)
        client = APIClient()
        client.cookies["openzev_access"] = make_jwt_for_user(self.user, impersonator=(admin.pk, admin.session_version))["access"]
        self.assertEqual(verify(client, challenge).status_code, 403)
        _, key = create_api_key(self.user)
        client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
        self.assertEqual(verify(client, challenge).status_code, 403)
        client = APIClient(enforce_csrf_checks=True)
        client.cookies["openzev_access"] = make_jwt_for_user(self.user)["access"]
        self.assertEqual(verify(client, challenge).status_code, 403)
        self.user.must_change_password = True
        self.user.save(update_fields=["must_change_password"])
        self.assertEqual(verify(self.client, challenge).status_code, 403)
        setup = APIClient()
        setup.cookies["openzev_access"] = make_jwt_for_user(self.user, initial_setup=True)["access"]
        self.assertEqual(setup.post(KEYS, KEY).status_code, 403)
        self.assertEqual(setup.post(TOTP).status_code, 403)
        self.assertEqual(setup.post(INITIAL, PASSWORD).status_code, 200)

    def test_expiry_while_waiting_for_the_account_lock_does_not_consume_a_factor(self):
        secret = sensitive(self.client, TOTP).data["secret"]
        code = self.client.post(TOTP + "confirm/", {"code": pyotp.TOTP(secret).now()}).data["recovery_codes"][0]
        acquire = reauth.lock_current_session
        for expiry in ("challenge", "access"):
            challenge = self.challenge()
            with self.subTest(expiry=expiry), patch("django.core.signing.time.time", return_value=time.time()) as clock:
                def after_wait(request):
                    user = acquire(request)
                    if expiry == "challenge":
                        clock.return_value += 301
                    else:
                        request.auth["exp"] = int(timezone.now().timestamp()) - 1
                    return user

                with patch("accounts.reauth.lock_current_session", side_effect=after_wait):
                    response = verify(self.client, challenge, code=code)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.data["code"], "reauth_expired")
                self.assertFalse(self.user.mfa_recovery_codes.filter(used_at__isnull=False).exists())

    def test_pending_passwordless_passkey_login_only_permits_initial_password_confirmation(self):
        key = SoftAuthenticator()
        register_passkey(self.client, key)
        self.user.set_unusable_password()
        self.user.must_change_password = True
        self.user.save(update_fields=["password", "must_change_password"])
        self.client = APIClient()
        self.assertEqual(sign_in_with(self.client, key).status_code, 200)
        challenge = self.challenge(INITIAL, PASSWORD)
        proof = verify(self.client, challenge, passkey=key).data["proof"]
        self.assertEqual(self.issue(proof).status_code, 403)
        self.assertEqual(self.client.post(REGISTER_BEGIN_URL).data["code"], "initial_password_required")
        self.assertEqual(self.client.post(INITIAL, PASSWORD, HTTP_X_REAUTH_TOKEN=proof).status_code, 200)

    def test_pending_federated_login_can_only_confirm_the_first_password_by_mail(self):
        self.user.set_unusable_password()
        self.user.must_change_password = True
        self.user.save(update_fields=["password", "must_change_password"])
        provider = make_provider()
        claims = {"sub": "federated", "email": self.user.email, "email_verified": True}
        SocialAccount.objects.create(user=self.user, provider=provider, uid=claims["sub"], extra_data=claims)
        self.client = APIClient()
        start = self.client.post("/api/v1/auth/oauth/login/testidp/", {}, format="json")
        with fake_provider_http({"access_token": "at"}, claims):
            callback = self.client.get("/api/v1/auth/oauth/callback/testidp/", {"code": "c", "state": redirect_state(start)})
        exchange = self.client.post("/api/v1/auth/oauth/token-exchange/", {
            "code": parse_qs(urlsplit(callback.url).query)["code"][0],
        }, format="json")
        self.assertEqual(exchange.status_code, 200)
        challenge = self.challenge(INITIAL, PASSWORD)
        self.assertEqual(self.client.post(REAUTH, {"challenge": challenge, "method": "send_email"}).status_code, 202)
        code = mail.outbox[0].body.split(": ")[-1].splitlines()[0]
        proof = self.client.post(REAUTH, {"challenge": challenge, "method": "email", "email_code": code}).data["proof"]
        self.assertEqual(self.client.post(REGISTER_BEGIN_URL, HTTP_X_REAUTH_TOKEN=proof).status_code, 403)
        self.assertEqual(self.client.post(INITIAL, PASSWORD, HTTP_X_REAUTH_TOKEN=proof).status_code, 200)

    def test_initial_password_setup_is_timed_and_an_ordinary_session_is_insufficient(self):
        self.user.set_unusable_password()
        self.user.save(update_fields=["password"])
        self.assertEqual(self.client.post(INITIAL, PASSWORD).status_code, 403)
        setup = APIClient()
        participant_token = make_jwt_for_user(self.user, participant_link=True, password_recovery=True)["access"]
        setup.cookies["openzev_access"] = make_jwt_for_user(self.user, initial_setup=True)["access"]
        with patch("accounts.views.timezone.now", return_value=timezone.now() + timedelta(minutes=16)):
            self.assertEqual(setup.post(INITIAL, PASSWORD).data["code"], "reauth_setup_expired")
            setup.cookies["openzev_access"] = participant_token
            self.assertEqual(setup.post(INITIAL, PASSWORD).data["code"], "reauth_link_expired")
        self.user.refresh_from_db()
        self.assertFalse(self.user.has_usable_password())

    def test_non_object_admin_updates_are_rejected_by_the_serializer(self):
        authenticate(self.client, make_user("admin", UserRole.ADMIN))
        for update in (self.client.patch, self.client.put):
            for body in ("null", "42"):
                response = update(f"/api/v1/auth/users/{self.user.pk}/", body, content_type="application/json")
                self.assertEqual(response.status_code, 400)

    def test_password_validation_precedes_confirmation_and_preserves_spaces(self):
        secret = sensitive(self.client, TOTP).data["secret"]
        codes = self.client.post(TOTP + "confirm/", {"code": pyotp.TOTP(secret).now()}).data["recovery_codes"]
        self.user.set_password("  current password  ")
        self.user.save(update_fields=["password"])
        path = ME + "change-password/"
        data = {"old_password": "  current password  ", "new_password": "123"}
        self.assertEqual(self.client.post(path, data).status_code, 400)
        data["new_password"] = "  My new login 42!!  "
        changed = sensitive(self.client, path, data, password=data["old_password"], code=codes[0])
        self.assertEqual(changed.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(data["new_password"]))

    def test_admin_rechecks_own_credentials_and_the_specific_target(self):
        client = APIClient()
        admin = make_user("admin", UserRole.ADMIN)
        authenticate(client, admin)
        target = f"/api/v1/auth/users/{self.user.pk}/"
        body = {"email": "replaced@example.org"}
        challenge = client.patch(target, body).data["params"]["challenge"]
        proof = verify(client, challenge).data["proof"]
        self.assertEqual(client.delete(target + "mfa/", HTTP_X_REAUTH_TOKEN=proof).status_code, 403)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.email, body["email"])
        self.assertEqual(client.patch(target, body, HTTP_X_REAUTH_TOKEN=proof).status_code, 200)

    def test_admin_creation_elevation_and_reactivation_need_confirmation(self):
        admin = APIClient()
        authenticate(admin, make_user("admin", UserRole.ADMIN))
        users = "/api/v1/auth/users/"
        data = {
            "username": "new_admin", "role": "admin", "email": "new_admin@example.org",
            "first_name": "New", "last_name": "Admin",
        }
        self.assertEqual(admin.post(users, data, format="json").data["code"], "reauth_required")
        self.assertFalse(User.objects.filter(username="new_admin").exists())
        detail = f"{users}{self.user.pk}/"
        self.assertEqual(admin.patch(detail, {"role": "admin"}).data["code"], "reauth_required")
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_admin)
        self.assertEqual(admin.patch(detail, {"is_active": False}, format="json").status_code, 200)
        self.assertEqual(admin.patch(detail, {"is_active": True}, format="json").data["code"], "reauth_required")
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertEqual(sensitive(admin, users, data).status_code, 201)

    def test_wizard_cannot_issue_a_new_owner_login_from_a_session_or_an_api_key_alone(self):
        from zev.models import Zev

        admin = make_user("wizard_admin", UserRole.ADMIN)
        client = APIClient()
        authenticate(client, admin)
        url = "/api/v1/zev/zevs/create-with-owner/"
        payload = {
            "name": "Unconfirmed", "start_date": "2026-02-01", "zev_type": "vzev", "billing_interval": "monthly",
            "owner": {"first_name": "Example", "last_name": "Owner", "email": "owner@example.com"},
            "metering_points": [{"meter_id": "OWNER-NEW", "meter_type": "consumption"}],
        }
        self.assertEqual(client.post(url, payload, format="json").data["code"], "reauth_required")
        _, key = create_api_key(admin)
        client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
        self.assertEqual(client.post(url, payload, format="json").status_code, 403)
        self.assertFalse(User.objects.filter(email="owner@example.com").exists())
        self.assertFalse(Zev.objects.filter(name="Unconfirmed").exists())

    def test_forced_change_can_verify_with_an_existing_passkey_without_a_setup_grant(self):
        key = SoftAuthenticator()
        register_passkey(self.client, key)
        self.user.must_change_password = True
        self.user.save(update_fields=["must_change_password"])
        self.client = APIClient()
        self.assertEqual(sign_in_with(self.client, key).status_code, 200)
        url = ME + "change-password/"
        body = {**PASSWORD, "old_password": "pass1234"}
        proof = verify(self.client, self.challenge(url, body), passkey=key).data["proof"]
        self.assertEqual(self.issue(proof).status_code, 403)
        self.assertEqual(self.client.post(url, body, HTTP_X_REAUTH_TOKEN=proof).status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.must_change_password)

    def test_expired_forced_change_window_requires_fresh_verification(self):
        key = SoftAuthenticator()
        register_passkey(self.client, key)
        self.user.must_change_password = True
        self.user.save(update_fields=["must_change_password"])
        browser = APIClient()
        browser.cookies["openzev_access"] = make_jwt_for_user(self.user, initial_setup=True)["access"]
        with patch("accounts.views.timezone.now", return_value=timezone.now() + timedelta(minutes=16)):
            changed = sensitive(browser, ME + "change-password/", {**PASSWORD, "old_password": "pass1234"}, passkey=key)
        self.assertEqual(changed.status_code, 200)

    @patch.object(reauth.ReauthThrottle, "THROTTLE_RATES", {"auth_reauth": "1/hour"})
    def test_current_password_failures_are_audited_and_share_the_confirmation_budget(self):
        challenge = self.challenge()
        response = self.client.post(ME + "change-password/", {**PASSWORD, "old_password": "wrong"})
        self.assertEqual(response.status_code, 400)
        event = AuditEvent.objects.get(action_type="auth.reauthenticate")
        self.assertEqual(event.status, "failed")
        self.assertEqual(event.metadata_json, {"method": "password"})
        self.assertEqual(verify(self.client, challenge).status_code, 429)

    def test_admin_mfa_reset_and_provider_edits_require_proof_before_mutation(self):
        key = SoftAuthenticator()
        register_passkey(self.client, key)
        admin = APIClient()
        authenticate(admin, make_user("admin", UserRole.ADMIN))
        provider = make_provider()
        reset = admin.delete(f"/api/v1/auth/users/{self.user.pk}/mfa/")
        edit = admin.patch(f"/api/v1/auth/oauth/providers/config/{provider.pk}/", {"enabled": False}, format="json")
        for response in (reset, edit):
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.data["code"], "reauth_required")
        provider.refresh_from_db()
        self.assertTrue(provider.enabled)
        self.assertTrue(self.user.webauthn_credentials.exists())

    def test_existing_factor_is_required_and_each_code_works_only_once(self):
        old_proof = self.proof()
        secret = sensitive(self.client, TOTP).data["secret"]
        totp = pyotp.TOTP(secret)
        codes = self.client.post(TOTP + "confirm/", {"code": totp.now()}).data["recovery_codes"]
        self.assertEqual(self.issue(old_proof).status_code, 403)
        for url, data in (
            (ME + "change-password/", {**PASSWORD, "old_password": "pass1234"}),
            (ME + "email-change/", {"new_email": "new@example.org", "current_password": "pass1234"}),
            (CODES, {}), (REGISTER_BEGIN_URL, {}), (KEYS, KEY),
        ):
            challenge = self.challenge(url, data)
            self.assertEqual(verify(self.client, challenge).status_code, 400)
        self.assertEqual(verify(self.client, challenge, code=codes[0], password="wrong").status_code, 400)
        self.assertEqual(verify(self.client, challenge, code=codes[0]).status_code, 200)
        self.assertEqual(verify(self.client, challenge, code=codes[0]).status_code, 400)
        next_step = timezone.now() + timedelta(seconds=30)
        next_code = totp.at(next_step)
        with patch("accounts.models.timezone.now", return_value=next_step):
            self.assertEqual(verify(self.client, challenge, code=next_code).status_code, 200)
            self.assertEqual(verify(self.client, challenge, code=next_code).status_code, 400)
        with override_settings(MFA_ENCRYPTION_KEYS=[]):
            self.assertEqual(verify(self.client, challenge, code=next_code).status_code, 503)
        reasons = AuditEvent.objects.filter(action_type="auth.reauthenticate", status="failed").values_list(
            "metadata_json__reason", flat=True,
        )
        self.assertTrue({"invalid_credentials", "invalid_code", "replayed_code", "mfa_key_missing"} <= set(reasons))

    def test_passkey_verification_is_separate_from_login_and_checks_ownership(self):
        key = SoftAuthenticator()
        register_passkey(self.client, key)
        other = APIClient()
        authenticate(other, make_user("other_key"))
        foreign = SoftAuthenticator()
        register_passkey(other, foreign)
        challenge = self.challenge()
        self.assertEqual(verify(self.client, challenge, passkey=foreign).status_code, 400)
        login = self.client.post("/api/v1/auth/passkeys/authenticate/begin/", {}, format="json").data
        data = {"method": "passkey", "credential": key.assert_(login), "challenge": challenge}
        self.assertEqual(self.client.post(REAUTH, data, format="json").status_code, 400)
        verified = verify(self.client, challenge, passkey=key)
        self.assertFalse(verified.cookies)
        self.assertEqual(self.issue(verified.data["proof"]).status_code, 201)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())

    def test_registration_cannot_be_completed_from_a_different_or_expired_session(self):
        options = sensitive(self.client, REGISTER_BEGIN_URL).data
        data = {"credential": SoftAuthenticator().register(options)}
        second = APIClient()
        authenticate(second, self.user)
        self.assertEqual(second.post(REGISTER_COMPLETE_URL, data, format="json").status_code, 400)
        with patch("accounts.reauth.timezone.now", return_value=timezone.now() + timedelta(minutes=6)):
            self.assertEqual(self.client.post(REGISTER_COMPLETE_URL, data, format="json").status_code, 400)
        self.assertFalse(self.user.webauthn_credentials.exists())

    def test_passkey_counter_regression_is_denied_and_audited(self):
        key = SoftAuthenticator()
        register_passkey(self.client, key)
        challenge = self.challenge()
        self.assertEqual(verify(self.client, challenge, passkey=key).status_code, 200)
        key.sign_count = 0
        self.assertEqual(verify(self.client, challenge, passkey=key).status_code, 400)
        event = AuditEvent.objects.get(action_type="auth.passkey.sign_count_regression")
        self.assertEqual(event.status, "denied")
        self.assertEqual(event.metadata_json["reported"], 1)

    def test_federated_mail_challenge_can_only_bootstrap_a_first_local_method(self):
        secret = sensitive(self.client, TOTP).data["secret"]
        codes = self.client.post(TOTP + "confirm/", {"code": pyotp.TOTP(secret).now()}).data["recovery_codes"]
        mail.outbox.clear()
        self.user.set_unusable_password()
        self.user.save(update_fields=["password"])
        provider = make_provider()
        identity = SocialAccount.objects.create(user=self.user, provider=provider, uid="opaque")
        self.assertEqual(self.client.post(INITIAL, PASSWORD).data["code"], "reauth_unavailable")
        identity.extra_data = {"email": self.user.email, "email_verified": True}
        identity.save()
        self.assertEqual(self.client.post(KEYS, KEY).data["code"], "reauth_unavailable")
        self.assertEqual(self.client.delete(ME + f"social-accounts/{identity.pk}/").status_code, 409)
        challenge = self.challenge(INITIAL, PASSWORD)
        sent = self.client.post(REAUTH, {"challenge": challenge, "method": "send_email"}, HTTP_ACCEPT_LANGUAGE="it-CH")
        self.assertEqual(sent.status_code, 202)
        self.assertIn("cinque minuti", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        code = mail.outbox[0].body.split(": ")[-1].splitlines()[0]
        data = {"challenge": challenge, "method": "email", "email_code": code}
        self.assertEqual(self.client.post(REAUTH, {**data, "email_code": "mistyped", "code": codes[0]}).status_code, 400)
        self.assertEqual(self.client.post(REAUTH, data).status_code, 400)
        proof = self.client.post(REAUTH, {**data, "code": codes[0]}).data["proof"]
        self.assertEqual(self.client.post(REAUTH, {**data, "code": codes[1]}).status_code, 400)
        self.assertEqual(self.user.mfa_recovery_codes.filter(used_at__isnull=False).count(), 1)
        self.assertEqual(self.issue(proof).status_code, 403)
        self.assertEqual(self.client.post(INITIAL, PASSWORD, HTTP_X_REAUTH_TOKEN=proof).status_code, 200)

    def test_oauth_link_requires_current_session_and_provider_after_redirect(self):
        provider = make_provider()
        callback = f"/api/v1/auth/oauth/callback/{provider.name}/"
        for change in ("switch", "policy", "disabled", "expired"):
            authenticate(self.client, self.user)
            provider.enabled = True
            provider.save()
            start = sensitive(self.client, LINK)
            self.assertEqual(start.status_code, 200)
            if change == "switch":
                authenticate(self.client, make_user("switched"))
            elif change == "policy":
                provider.require_mfa_claim = True
                provider.save()
            elif change == "disabled":
                provider.enabled = False
                provider.save()
            else:
                cache.clear()
            with patch("accounts.views_oauth._exchange_code_for_tokens", return_value={"access_token": "at"}) as exchange, patch(
                "accounts.views_oauth._fetch_user_info", return_value={"sub": "new", "amr": ["mfa"]},
            ):
                response = self.client.get(callback, {"state": redirect_state(start), "code": "c"})
            if change != "switch":
                exchange.assert_not_called()
            self.assertIn("oauth_error=", response.url)
            self.assertFalse(SocialAccount.objects.exists())

    def test_a_delayed_mail_failure_does_not_revoke_a_newer_setup_code(self):
        self.user.set_unusable_password()
        self.user.save(update_fields=["password"])
        SocialAccount.objects.create(
            user=self.user, provider=make_provider(), uid="mail",
            extra_data={"email": self.user.email, "email_verified": True},
        )
        challenge = self.challenge(INITIAL, PASSWORD)
        send = {"challenge": challenge, "method": "send_email"}

        def fail_after_another_send(*args, **kwargs):
            with patch("accounts.reauth.send_mail", mail.send_mail):
                self.assertEqual(self.client.post(REAUTH, send).status_code, 202)
            return 0

        with patch("accounts.reauth.send_mail", side_effect=fail_after_another_send):
            self.assertEqual(self.client.post(REAUTH, send).status_code, 503)
        code = mail.outbox[0].body.split(": ")[-1].splitlines()[0]
        confirmed = self.client.post(REAUTH, {"challenge": challenge, "method": "email", "email_code": code})
        self.assertEqual(confirmed.status_code, 200)

    def test_provider_revision_is_rechecked_after_waiting_for_the_account(self):
        provider = make_provider()
        start = sensitive(self.client, LINK)
        self.assertEqual(start.status_code, 200)
        acquire = User.objects.locked

        def change_before_lock():
            provider.display_name = "Reconfigured"
            provider.save()
            return acquire()

        with (
            fake_provider_http({"access_token": "at"}, {"sub": "identity"}),
            patch("accounts.views_oauth.User.objects.locked", side_effect=change_before_lock),
        ):
            response = self.client.get("/api/v1/auth/oauth/callback/testidp/", {"state": redirect_state(start), "code": "c"})
        self.assertIn("oauth_error=session_revoked", response.url)
        self.assertFalse(SocialAccount.objects.exists())

    def test_missing_provider_mfa_when_linking_returns_to_the_account(self):
        make_provider(require_mfa_claim=True)
        start = sensitive(self.client, LINK)
        self.assertEqual(start.status_code, 200)
        with fake_provider_http({"access_token": "at"}, {"sub": "identity"}):
            response = self.client.get("/api/v1/auth/oauth/callback/testidp/", {
                "state": redirect_state(start), "code": "c",
            })
        self.assertTrue(response.url.endswith("/account?oauth_error=mfa_claim_missing"))
        self.assertFalse(SocialAccount.objects.exists())

    @patch.object(reauth.ReauthThrottle, "THROTTLE_RATES", {"auth_reauth": "1/hour"})
    def test_passkey_start_is_limited_separately_from_verification(self):
        register_passkey(self.client, SoftAuthenticator())
        cache.clear()
        challenge = self.challenge()
        begin = {"challenge": challenge, "method": "begin_passkey"}
        self.assertEqual(self.client.post(REAUTH, begin).status_code, 200)
        self.assertEqual(self.client.post(REAUTH, begin).status_code, 429)
        self.assertEqual(verify(self.client, challenge, password="bad").status_code, 400)
        self.assertEqual(verify(self.client, challenge).status_code, 429)
