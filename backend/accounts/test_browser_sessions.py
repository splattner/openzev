"""Login lifetime, single-use refresh and independently revocable devices."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from audit.models import AuditEvent
from testing.helpers import make_user
from testing.passkeys import ORIGIN, RP_ID, SoftAuthenticator, register_passkey
from testing.reauth import sensitive

from . import mfa
from .cookies import ACCESS_COOKIE, ADMIN_REFRESH_COOKIE, REFRESH_COOKIE
from .jwt_utils import device_family, make_jwt_for_user
from .models import BrowserSession, OAuthExchangeCode, OAuthProvider, OAuthState, User, UserRole
from .session_revocation import revoke_sessions
from .tasks import cleanup_expired_oauth_tokens
from .test_api_keys import create_api_key

AUTH = "/api/v1/auth/"
ME = AUTH + "me/"
ACTIVITY = ME + "sessions/activity/"
INSPECT = ME + "sessions/inspect/"
OTHERS = ME + "sessions/revoke/"
REFRESH = AUTH + "token/refresh/"
STOP = AUTH + "users/stop-impersonation/"


def revoke_url(handle):
    return f"{ME}sessions/{handle}/revoke/"


def client_for(tokens):
    client = APIClient()
    client.cookies[ACCESS_COOKIE] = tokens["access"]
    client.cookies[REFRESH_COOKIE] = tokens["refresh"]
    return client


def refresh_only(raw):
    client = APIClient()
    client.cookies[REFRESH_COOKIE] = raw
    return client.post(REFRESH)


class BrowserSessionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("devices")
        self.tokens = make_jwt_for_user(self.user)
        self.session = self.user.browser_sessions.get()
        self.client = client_for(self.tokens)

    def inspect(self):
        response = self.client.post(INSPECT, {"password": "pass1234"})
        self.assertEqual(response.status_code, 200, response.content)
        return response.data

    def assert_ended(self, tokens):
        cookie = client_for(tokens)
        self.assertEqual(cookie.get(ME).status_code, 401)
        self.assertEqual(cookie.post(ACTIVITY).status_code, 401)
        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(bearer.get(ME).status_code, 401)
        self.assertEqual(refresh_only(tokens["refresh"]).status_code, 401)

    def test_default_idle_boundary_no_poll_or_refresh_extension(self):
        stamp = self.session.started_at
        self.assertEqual(self.session.expires_at, stamp + timedelta(hours=12))
        with patch("django.utils.timezone.now", return_value=stamp + timedelta(minutes=29)):
            self.assertEqual(self.client.get(ME).status_code, 200)
            self.assertEqual(self.client.get(ACTIVITY).status_code, 200)
            self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.session.refresh_from_db()
        self.assertEqual(self.session.last_active_at, stamp)
        with patch("django.utils.timezone.now", return_value=stamp + timedelta(minutes=30)):
            self.assert_ended({name: self.client.cookies["openzev_" + name].value for name in ("access", "refresh")})

    def test_activity_advances_idle_only_and_absolute_expiry_stops_access(self):
        now = timezone.now()
        BrowserSession.objects.update(last_active_at=now - timedelta(minutes=29), expires_at=now + timedelta(minutes=5))
        result = self.client.post(ACTIVITY)
        self.assertEqual(result.status_code, 200)
        self.assertIn(result.data["remaining_seconds"], (299, 300))
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.assertEqual(RefreshToken(self.client.cookies[REFRESH_COOKIE].value)["exp"],
                         int((now + timedelta(minutes=5)).timestamp()))
        BrowserSession.objects.update(expires_at=now)
        self.assert_ended(self.tokens)
        self.assertEqual(cleanup_expired_oauth_tokens()["deleted_sessions"], 1)
        self.assertFalse(BrowserSession.objects.exists())

    def test_rollback_command_invalidates_old_reader_versions_and_pending_flows(self):
        unregistered = make_user("legacy_only")
        version = unregistered.session_version
        OAuthExchangeCode.objects.create(user=self.user, code="pending")
        OAuthState.objects.create(state="pending", provider=OAuthProvider.objects.create(name="rollback"))
        with self.assertRaises(CommandError):
            call_command("retire_browser_sessions")
        self.assertTrue(BrowserSession.objects.exists())
        call_command("retire_browser_sessions", "--confirm")
        self.assertFalse(BrowserSession.objects.exists())
        self.assertFalse(OAuthExchangeCode.objects.exists())
        self.assertFalse(OAuthState.objects.exists())
        unregistered.refresh_from_db()
        self.assertEqual(unregistered.session_version, version + 1)
        self.user.refresh_from_db()
        self.assertGreater(self.user.session_version, self.session.version)
        self.assert_ended(self.tokens)

    def test_legacy_tokens_never_bootstrap_a_session(self):
        old = RefreshToken.for_user(self.user)
        old["sv"] = self.user.session_version
        self.assert_ended({"refresh": str(old), "access": str(old.access_token)})
        self.assertEqual(self.user.browser_sessions.count(), 1)

    def test_rotation_conflict_never_reissues_or_clears_cookies_and_late_reuse_ends_only_this_login(self):
        other = client_for(make_jwt_for_user(self.user))
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        stale = refresh_only(self.tokens["refresh"])
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.data["code"], "refresh_conflict")
        self.assertFalse(stale.cookies)
        self.assertEqual(self.client.get(ME).status_code, 200)
        BrowserSession.objects.filter(pk=self.session.pk).update(rotated_at=timezone.now() - timedelta(seconds=11))
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.refresh.reuse").exists())
        self.assertEqual(refresh_only(self.tokens["refresh"]).status_code, 401)
        event = AuditEvent.objects.get(action_type="auth.refresh.reuse")
        self.assertNotIn(str(self.session.pk), str(event.metadata_json))
        self.assertEqual(self.client.get(ME).status_code, 401)
        self.assertEqual(self.client.post(REFRESH).status_code, 401)
        self.assertEqual(other.get(ME).status_code, 200)

    def test_sign_in_binds_the_following_identity_load_to_the_completed_login(self):
        browser = APIClient()
        response = browser.post(AUTH + "token/", {"username": self.user.username, "password": "pass1234"}, format="json")
        handle = response["X-OpenZEV-Session"]
        self.assertEqual(browser.get(ME).data["session_context"], handle)
        self.assertEqual(self.client.get(ME, HTTP_X_OPENZEV_SESSION=handle).status_code, 401)

    def test_page_from_another_login_cannot_write_refresh_or_log_out_under_changed_cookies(self):
        other = client_for(make_jwt_for_user(self.user))
        other.credentials(HTTP_X_OPENZEV_SESSION=str(self.session.handle))
        # Credential completion with ambient cookies must also respect a tab switch.
        for path in (ACTIVITY, REFRESH, AUTH + "logout/", AUTH + "verify-email/", AUTH + "token/mfa/",
                     AUTH + "passkeys/authenticate/complete/", AUTH + "oauth/token-exchange/"):
            response = other.post(path, {}, format="json")
            self.assertEqual(response.status_code, 401)
            self.assertFalse(response.cookies)
        other.credentials()
        self.assertEqual(other.get(ME).status_code, 200)
        self.assertEqual(self.client.get(ME).status_code, 200)

    def test_mobile_edge_does_not_inherit_the_compatibility_browser_label(self):
        for agent in ("Chrome/123 Mobile Safari/537 EdgA/120", "EdgiOS/120 Mobile Safari/605"):
            request = RequestFactory().get("/", HTTP_USER_AGENT=agent)
            self.assertEqual(device_family(request), "Edge")

    def test_inspection_minimizes_metadata_and_requires_current_factor(self):
        other = APIClient()
        other.post(AUTH + "token/", {"username": self.user.username, "password": "pass1234"}, format="json",
                   HTTP_USER_AGENT="private Chrome/123.456")
        self.assertEqual(self.client.post(INSPECT, {"password": "wrong"}).status_code, 403)
        missing = self.client.post(OTHERS)
        self.assertEqual(missing.status_code, 403)
        self.assertEqual(missing.data["code"], "session_proof_expired")
        rows = self.inspect()["sessions"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(row["current"] for row in rows), 1)
        self.assertEqual(rows[0]["device"], "Chrome")
        self.assertEqual(set(rows[0]), {"id", "device", "impersonation", "current", "started_at",
                                       "last_active_at", "expires_at"})
        self.assertNotIn(str(self.session.pk), repr(rows))
        self.assertNotIn("private", repr(rows))
        self.assertNotIn("wrong", repr(AuditEvent.objects.values_list("metadata_json", flat=True)))

    def test_revocation_approval_is_single_use_and_bound_to_account_and_login(self):
        other_tokens = make_jwt_for_user(self.user)
        other = client_for(other_tokens)
        stranger = make_user("unrelated")
        foreign = client_for(make_jwt_for_user(stranger))
        response = self.inspect()
        proof = {"proof": response["proof"]}
        url = revoke_url(next(row["id"] for row in response["sessions"] if not row["current"]))
        self.assertEqual(foreign.post(url, proof).status_code, 403)
        self.assertEqual(other.post(url, proof).status_code, 403)
        self.assertEqual(self.client.post(url, proof).status_code, 200)
        self.assertEqual(self.client.post(OTHERS, proof).status_code, 403)
        self.assert_ended(other_tokens)
        self.assertEqual(self.client.get(ME).status_code, 200)
        self.assertEqual(foreign.get(ME).status_code, 200)
        self.assertEqual(self.client.post(revoke_url(stranger.browser_sessions.get().handle),
                                          {"proof": self.inspect()["proof"]}).status_code, 404)

    def test_bad_proofs_cannot_exhaust_another_logins_revocation_budget(self):
        other = client_for(make_jwt_for_user(self.user))
        with patch("accounts.views_sessions.SessionRevokeThrottle.rate", "1/hour", create=True):
            self.assertEqual(other.post(OTHERS, {"proof": "invalid"}).status_code, 403)
            self.assertEqual(other.post(OTHERS, {"proof": "invalid"}).status_code, 429)
            self.assertEqual(self.client.post(OTHERS, {"proof": self.inspect()["proof"]}).status_code, 200)

    def test_current_session_only_clears_browser_without_account_logout(self):
        other = client_for(make_jwt_for_user(self.user))
        response = self.client.post(revoke_url(self.session.handle), {"proof": self.inspect()["proof"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies[REFRESH_COOKIE]["max-age"], 0)
        self.assert_ended(self.tokens)
        self.assertEqual(other.get(ME).status_code, 200)

    def test_refresh_and_password_state_change_invalidate_inspection(self):
        proof = self.inspect()["proof"]
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.assertEqual(self.client.post(OTHERS, {"proof": proof}).status_code, 403)
        self.assertEqual(client_for(self.tokens).post(OTHERS, {"proof": proof}).status_code, 403)
        proof = self.inspect()["proof"]
        User.objects.filter(pk=self.user.pk).update(must_change_password=True)
        self.assertEqual(self.client.post(OTHERS, {"proof": proof}).status_code, 403)

    @override_settings(WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
    def test_passwordless_inspection_requires_a_fresh_session_scoped_passkey(self):
        key = SoftAuthenticator()
        self.assertEqual(register_passkey(self.client, key).status_code, 201)
        self.user.set_unusable_password()
        self.user.save()
        begin = self.client.post(INSPECT, {"begin_passkey": True})
        assertion = {"credential": key.assert_(begin.data)}
        other = client_for(make_jwt_for_user(self.user))
        self.assertEqual(other.post(INSPECT, assertion, format="json").status_code, 403)
        self.assertEqual(self.client.post(INSPECT, assertion, format="json").status_code, 200)
        self.assertEqual(self.client.post(INSPECT, assertion, format="json").status_code, 403)
        key.sign_count = 0
        begin = self.client.post(INSPECT, {"begin_passkey": True})
        assertion = {"credential": key.assert_(begin.data)}
        self.assertEqual(self.client.post(INSPECT, assertion, format="json").status_code, 403)
        self.assertTrue(AuditEvent.objects.filter(action_type="auth.passkey.sign_count_regression").exists())

    @override_settings(WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
    def test_available_session_methods_follow_the_login_origin(self):
        self.assertEqual(register_passkey(self.client, SoftAuthenticator()).status_code, 201)
        User.objects.filter(pk=self.user.pk).update(password_from_participant_link=True)
        self.user.webauthn_credentials.update(from_participant_link=True)
        status = ME + "mfa/"
        self.assertEqual(self.client.get(status).data["session_verification"], {"password": False, "passkey": False})
        self.assertEqual(self.client.post(INSPECT, {"password": "pass1234"}).status_code, 403)
        participant = client_for(make_jwt_for_user(self.user, participant_link=True))
        self.assertEqual(participant.get(status).data["session_verification"], {"password": True, "passkey": True})

    def test_delayed_refresh_rejection_leaves_new_sign_in_alone(self):
        revoke_sessions(self.user)
        fresh = client_for(make_jwt_for_user(self.user))
        response = refresh_only(self.tokens["refresh"])
        self.assertEqual(response.status_code, 401)
        # Apply a delayed response after the new cookies, as a browser would.
        fresh.cookies.update(response.cookies)
        self.assertEqual(fresh.get(ME).status_code, 200)
        self.assertEqual(fresh.post(REFRESH).status_code, 200)

    def test_api_keys_and_missing_csrf_cannot_manage_logins(self):
        _, key = create_api_key(self.user)
        script = APIClient()
        script.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
        browser = APIClient(enforce_csrf_checks=True)
        browser.cookies[ACCESS_COOKIE] = self.tokens["access"]
        for client in (script, browser):
            for path in (ACTIVITY, INSPECT, OTHERS, revoke_url(self.session.handle)):
                self.assertEqual(client.post(path, {"password": "pass1234"}).status_code, 403)
        BrowserSession.objects.all().delete()
        profile = script.get(ME)
        self.assertEqual(profile.status_code, 200)
        self.assertNotIn("session_context", profile.data)
        self.assertNotIn("session_remaining_seconds", profile.data)

    def test_replacement_preserves_assurance_start_and_earliest_deadline(self):
        until = int(timezone.now().timestamp()) + 600
        tokens = make_jwt_for_user(self.user, mfa_verified=True, mfa_setup_until=until)
        self.client = client_for(tokens)
        before = self.user.browser_sessions.latest("started_at")
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.assertEqual(self.client.post(OTHERS, {"proof": self.inspect()["proof"]}).status_code, 200)
        after = self.user.browser_sessions.get()
        self.assertEqual(after.started_at, before.started_at)
        self.assertEqual(after.expires_at, before.expires_at)
        self.assertEqual(after.handle, before.handle)
        for cls, cookie in ((AccessToken, ACCESS_COOKIE), (RefreshToken, REFRESH_COOKIE)):
            token = cls(self.client.cookies[cookie].value)
            self.assertTrue(token["mfa_verified"])
            self.assertEqual(token["mfa_setup_until"], until)
            self.assertEqual(token["exp"], until)
        self.assert_ended(tokens)

    def test_pending_password_challenge_and_independent_setup_do_not_gain_mfa(self):
        challenge = mfa.issue_challenge(self.user, method="password")
        User.objects.filter(pk=self.user.pk).update(must_change_password=True)
        self.user.refresh_from_db()
        with self.assertRaises(mfa.MfaChallengeError):
            mfa.resolve_challenge(challenge)
        until = int(timezone.now().timestamp()) + 600
        client = client_for(make_jwt_for_user(self.user, independent_setup=True,
                                             setup_until=until + 60, initial_setup_until=until))
        self.assertEqual(client.post(REFRESH).status_code, 200)
        token = AccessToken(client.cookies[ACCESS_COOKIE].value)
        self.assertTrue(token["independent_setup"])
        self.assertEqual(token["setup_until"], until)
        self.assertNotIn("mfa_verified", token)
        self.assertEqual(client.post(INSPECT, {"password": "pass1234"}).status_code, 403)

    def test_initial_setup_cap_survives_replacement_even_after_setup_finishes(self):
        until = int(timezone.now().timestamp()) + 600
        self.user.must_change_password = True
        self.user.save(update_fields=["must_change_password"])
        self.client = client_for(make_jwt_for_user(
            self.user, setup_until=until + 30, initial_setup_until=until, mfa_setup_until=until + 60,
        ))
        changed = self.client.post(ME + "change-password/", {
            "old_password": "pass1234", "new_password": "Stronger-Battery-Deck-481",
        }, format="json")
        self.assertEqual(changed.status_code, 200, changed.content)
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        token = RefreshToken(self.client.cookies[REFRESH_COOKIE].value)
        self.assertNotIn("setup_until", token)
        self.assertEqual(token["mfa_setup_until"], until + 60)
        self.assertEqual(token["exp"], until)

    def test_each_role_transition_revokes_once_including_first_protection(self):
        operator = client_for(make_jwt_for_user(make_user("role_admin", UserRole.ADMIN)))
        for role in (UserRole.ADMIN, UserRole.USER, UserRole.ADMIN):
            login = make_jwt_for_user(self.user)
            version = self.user.session_version
            response = sensitive(operator, AUTH + f"users/{self.user.pk}/", {"role": role}, method="patch")
            self.assertEqual(response.status_code, 200, response.content)
            self.user.refresh_from_db()
            self.assertEqual(self.user.session_version, version + 1)
            self.assert_ended(login)

    def test_stop_respects_parked_refresh_collision_window_and_late_reuse(self):
        admin = make_user("parked", UserRole.ADMIN)
        other = client_for(make_jwt_for_user(admin))
        for late in (False, True):
            parked = make_jwt_for_user(admin)
            parent = admin.browser_sessions.latest("started_at")
            operator = client_for(parked)
            self.assertEqual(operator.post(AUTH + f"users/{self.user.pk}/impersonate/").status_code, 200)
            self.assertEqual(refresh_only(parked["refresh"]).status_code, 200)
            if late:
                BrowserSession.objects.filter(pk=parent.pk).update(rotated_at=timezone.now() - timedelta(seconds=11))
            self.assertEqual(operator.post(STOP).status_code, 400)
            self.assertEqual(admin.browser_sessions.filter(pk=parent.pk).exists(), not late)
            self.assertEqual(AuditEvent.objects.filter(action_type="auth.refresh.reuse").exists(), late)
            self.assertEqual(other.get(ME).status_code, 200)

    def test_impersonation_logout_ends_the_parked_login_and_audits_the_issuer(self):
        admin = make_user("logout_issuer", UserRole.ADMIN)
        other = client_for(make_jwt_for_user(admin))
        parked = make_jwt_for_user(admin)
        operator = client_for(parked)
        self.assertEqual(operator.post(AUTH + f"users/{self.user.pk}/impersonate/").status_code, 200)
        self.assertEqual(operator.post(AUTH + "logout/").status_code, 200)
        self.assert_ended(parked)
        self.assert_ended(self.tokens)
        self.assertEqual(other.get(ME).status_code, 200)
        event = AuditEvent.objects.get(action_type="auth.logout")
        self.assertEqual(event.metadata_json["impersonated_by"], admin.pk)

    def test_impersonation_is_bound_to_exact_parked_session_and_both_versions(self):
        admin = make_user("operator", UserRole.ADMIN)
        other = make_jwt_for_user(admin)
        operator = client_for(make_jwt_for_user(admin, mfa_verified=True))
        url = AUTH + f"users/{self.user.pk}/impersonate/"
        self.assertEqual(operator.post(url).status_code, 200)
        child = {name: operator.cookies["openzev_" + name].value for name in ("access", "refresh")}
        self.assertEqual(operator.post(INSPECT, {"password": "pass1234"}).status_code, 403)
        operator.cookies[ADMIN_REFRESH_COOKIE] = other["refresh"]
        self.assertEqual(operator.post(STOP).status_code, 400)
        self.assert_ended(child)
        self.assertEqual(refresh_only(other["refresh"]).status_code, 200)
        for account in (admin, self.user):
            operator = client_for(make_jwt_for_user(admin))
            self.assertEqual(operator.post(url).status_code, 200)
            tokens = {name: operator.cookies["openzev_" + name].value for name in ("access", "refresh")}
            revoke_sessions(account)
            self.assert_ended(tokens)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentRefreshTests(TransactionTestCase):
    def test_only_one_tab_can_advance_a_generation(self):
        user = make_user("tabs")
        tokens = make_jwt_for_user(user)
        start = Barrier(2)

        def rotate():
            try:
                start.wait(timeout=10)
                return refresh_only(tokens["refresh"])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = [future.result(timeout=15) for future in (pool.submit(rotate), pool.submit(rotate))]
        winner, loser = sorted(responses, key=lambda result: result.status_code)
        self.assertEqual([winner.status_code, loser.status_code], [200, 409])
        self.assertFalse(loser.cookies)
        self.assertEqual(refresh_only(winner.cookies[REFRESH_COOKIE].value).status_code, 200)
