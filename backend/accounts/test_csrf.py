"""CSRF for cookie-JWT — cookie unsafe requests need token, header clients don't."""

from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.tokens import RefreshToken

from audit.models import AuditEvent
from testing.factories import ParticipantFactory
from testing.helpers import authenticate, clear_vat_rates, make_user
from testing.passkeys import AUTH_BEGIN_URL, AUTH_COMPLETE_URL, ORIGIN, RP_ID, SoftAuthenticator, register_passkey
from zev import onboarding

from . import magic_links
from .api_keys import generate_key, hash_secret
from .cookies import ACCESS_COOKIE, OAUTH_BINDING_COOKIE, REFRESH_COOKIE, oauth_exchange_cookie_name
from .models import ApiKey, EmailVerificationToken, OAuthExchangeCode, OAuthState, User, UserRole
from .sign_in import SignInMethod, complete_sign_in
from .test_oauth import fake_provider_http, make_provider, redirect_state
from .throttling import AuthLoginThrottle, AuthMfaThrottle

_PW = {"old_password": "pass1234", "new_password": "new-password-1234"}
BOOTSTRAP = "/api/v1/auth/csrf/"
LOGIN = "/api/v1/auth/token/"
MFA = "/api/v1/auth/token/mfa/"
VERIFY = "/api/v1/auth/verify-email/"
MAGIC = "/api/v1/public/magic-link/consume/"
ONBOARD = "/api/v1/public/onboarding/consume/"
OAUTH_LOGIN = "/api/v1/auth/oauth/login/testidp/"
EXCHANGE = "/api/v1/auth/oauth/token-exchange/"
SIGN_IN = (LOGIN, MFA, VERIFY, MAGIC, ONBOARD, OAUTH_LOGIN, EXCHANGE, AUTH_BEGIN_URL, AUTH_COMPLETE_URL)


@override_settings(WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
class SignInCsrfTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = make_user("csrf_sign_in")
        self.password = {"email": self.user.email, "password": "pass1234"}

    def bootstrap(self):
        response = self.client.get(BOOTSTRAP)
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_X_CSRFTOKEN=response.data["csrfToken"])
        return self.client.cookies[settings.CSRF_COOKIE_NAME].value

    def assert_signed_in(self, response, previous):
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.cookies[ACCESS_COOKIE]["httponly"])
        self.assertTrue(response.cookies[REFRESH_COOKIE]["httponly"])
        self.assertNotEqual(response.cookies[settings.CSRF_COOKIE_NAME].value, previous)

    def test_bootstrap_is_anonymous_masked_and_not_cacheable(self):
        self.client.cookies[ACCESS_COOKIE] = "expired"
        self.client.credentials(HTTP_AUTHORIZATION="Bearer stale")
        response = self.client.get(BOOTSTRAP)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.cookies), {settings.CSRF_COOKIE_NAME})
        self.assertEqual(set(response.data), {"csrfToken"})
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("Cookie", response["Vary"])
        secret = response.cookies[settings.CSRF_COOKIE_NAME].value
        self.assertNotEqual(response.data["csrfToken"], secret)
        again = self.client.get(BOOTSTRAP)
        self.assertNotEqual(again.data["csrfToken"], response.data["csrfToken"])
        self.assertNotIn(settings.CSRF_COOKIE_NAME, again.cookies)
        self.assertIn("Cookie", again["Vary"])
        self.assertIn("no-store", again["Cache-Control"])
        self.client.cookies[settings.CSRF_COOKIE_NAME] = "invalid"
        repaired = self.client.get(BOOTSTRAP)
        self.assertNotEqual(repaired.cookies[settings.CSRF_COOKIE_NAME].value, "invalid")

    def test_late_bootstrap_cannot_replace_the_rotated_secret(self):
        previous = self.bootstrap()
        other_tab = APIClient(enforce_csrf_checks=True)
        other_tab.cookies[settings.CSRF_COOKIE_NAME] = previous
        delayed = other_tab.get(BOOTSTRAP)
        self.assert_signed_in(self.client.post(LOGIN, self.password, format="json"), previous)
        self.client.cookies.update(delayed.cookies)
        self.client.credentials(HTTP_X_CSRFTOKEN=delayed.data["csrfToken"])
        self.assertEqual(self.client.post("/api/v1/auth/token/refresh/").status_code, 403)

    def test_all_sign_in_posts_require_csrf_with_no_cookies(self):
        for url in SIGN_IN:
            with self.subTest(url=url):
                client = APIClient(enforce_csrf_checks=True)
                response = client.post(url, self.password, format="json")
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.data["code"], "csrf_failed")
                self.assertFalse(response.cookies)
        self.assertFalse(AuditEvent.objects.filter(action_type__startswith="auth.login").exists())
        self.user.refresh_from_db()
        self.assertIsNone(self.user.last_login)

    def test_new_issuer_cannot_skip_the_sign_in_permission(self):
        request = Request(APIRequestFactory().post(LOGIN, self.password, format="json"))
        with self.assertRaisesMessage(ValueError, "Sign-in requires CSRF verification."):
            complete_sign_in(request, self.user, method=SignInMethod.PASSWORD)

    def test_only_json_is_accepted_even_with_matching_csrf(self):
        self.bootstrap()
        for url in SIGN_IN:
            for content_type in ("application/x-www-form-urlencoded", "multipart/form-data", "text/plain", ""):
                with self.subTest(url=url, content_type=content_type):
                    response = self.client.generic("POST", url, b"{}", content_type=content_type)
                    self.assertEqual(response.status_code, 415)
                    self.assertFalse(response.cookies)
            for body in (b"[]", b"null", b"{"):
                with self.subTest(url=url, body=body):
                    response = self.client.generic("POST", url, body, content_type="application/json")
                    # Onboarding treats any parsed but invalid link as unknown.
                    expected = 404 if url == ONBOARD and body != b"{" else 400
                    self.assertEqual(response.status_code, expected)
                    self.assertFalse(response.cookies)
        self.assertFalse(OAuthState.objects.exists())

    @patch.object(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "1/hour"})
    @patch.object(AuthMfaThrottle, "THROTTLE_RATES", {"auth_mfa": "1/hour"})
    def test_malformed_json_counts_against_ip_limit_after_csrf(self):
        cache.clear()
        self.addCleanup(cache.clear)
        for url in (LOGIN, MFA):
            with self.subTest(url=url):
                self.client.credentials()
                self.assertEqual(self.client.post(url, b"{", content_type="application/json").status_code, 403)
                self.bootstrap()
                self.assertEqual(self.client.post(url, b"{", content_type="application/json").status_code, 400)
                self.assertEqual(self.client.post(url, b"{", content_type="application/json").status_code, 429)
        self.assertFalse(AuditEvent.objects.filter(action_type__startswith="auth.login").exists())

    def test_password_requires_both_cookie_and_header_even_with_authorization(self):
        secret = self.bootstrap()
        self.client.credentials()
        self.client.cookies[ACCESS_COOKIE] = "expired"
        self.assertEqual(self.client.post(LOGIN, self.password, format="json").status_code, 403)
        authenticate(self.client, self.user)
        self.assertEqual(self.client.post(LOGIN, self.password, format="json").status_code, 403)
        self.client.credentials(HTTP_X_CSRFTOKEN="x" * 32)
        with self.assertLogs("accounts.authentication", level="WARNING") as logs:
            self.assertEqual(self.client.post(LOGIN, self.password, format="json").status_code, 403)
            self.client.cookies.clear()
            self.client.credentials(HTTP_X_CSRFTOKEN=secret)
            self.assertEqual(self.client.post(LOGIN, self.password, format="json").status_code, 403)
        self.assertEqual([r.error_code for r in logs.records], ["csrf_token", "csrf_cookie"])
        self.assertNotIn(secret, str(logs.output))
        self.assertFalse(AuditEvent.objects.filter(action_type__startswith="auth.login").exists())

    def test_https_origin_and_referer_are_checked_before_login(self):
        secret = self.bootstrap()
        for headers in ({}, {"HTTP_ORIGIN": "null"}, {"HTTP_ORIGIN": "https://testserver.invalid"},
                        {"HTTP_REFERER": "https://untrusted.example/"}):
            with self.subTest(headers=headers):
                with self.assertLogs("accounts.authentication", level="WARNING") as logs:
                    response = self.client.post(LOGIN, self.password, format="json", secure=True, **headers)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(logs.records[0].error_code, "csrf_origin" if "HTTP_ORIGIN" in headers else "csrf_referer")
                for value in headers.values():
                    self.assertNotIn(value, str(logs.output))
                    self.assertNotIn(value, str(response.data))
                self.assertFalse(response.cookies)
        self.assert_signed_in(self.client.post(
            LOGIN, self.password, format="json", secure=True, HTTP_REFERER="https://testserver/login",
        ), secret)

    @override_settings(
        CORS_ALLOWED_ORIGINS=["https://ui.example", "https://read.example"],
        CSRF_TRUSTED_ORIGINS=["https://ui.example"],
    )
    def test_trusted_frontend_can_bootstrap_login_and_refresh_across_origins(self):
        trusted = {"secure": True, "HTTP_ORIGIN": "https://ui.example"}
        preflight = self.client.options(
            LOGIN, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type, x-csrftoken", **trusted,
        )
        self.assertIn("x-csrftoken", preflight["Access-Control-Allow-Headers"].lower())
        response = self.client.get(BOOTSTRAP, **trusted)
        self.assertEqual(response["Access-Control-Allow-Origin"], "https://ui.example")
        self.assertEqual(response["Access-Control-Allow-Credentials"], "true")
        secret = response.cookies[settings.CSRF_COOKIE_NAME].value
        self.client.credentials(HTTP_X_CSRFTOKEN=response.data["csrfToken"])
        self.assertEqual(self.client.post(
            LOGIN, self.password, format="json", secure=True, HTTP_ORIGIN="https://read.example",
        ).status_code, 403)
        self.assert_signed_in(self.client.post(LOGIN, self.password, format="json", **trusted), secret)
        refresh = "/api/v1/auth/token/refresh/"
        self.assertEqual(self.client.post(refresh, **trusted).status_code, 403)
        current = self.bootstrap()
        self.assertEqual(self.client.post(refresh, **trusted).status_code, 200)
        self.assertEqual(self.client.cookies[settings.CSRF_COOKIE_NAME].value, current)

    def test_password_rotation_and_first_authenticated_write(self):
        secret = self.bootstrap()
        failure = self.client.post(LOGIN, {**self.password, "password": "wrong"}, format="json")
        self.assertEqual(failure.status_code, 401)
        self.assertFalse(failure.cookies)
        response = self.client.post(LOGIN, self.password, format="json", secure=True, HTTP_ORIGIN="https://testserver")
        self.assert_signed_in(response, secret)
        url = "/api/v1/auth/me/change-password/"
        self.assertEqual(self.client.post(url, _PW, format="json").status_code, 403)
        self.client.credentials(HTTP_X_CSRFTOKEN=response.cookies[settings.CSRF_COOKIE_NAME].value)
        self.assertEqual(self.client.post(url, _PW, format="json").status_code, 200)

    def test_links_are_untouched_until_the_request_is_verified(self):
        pending = User.objects.create_user(username="pending_csrf", email="pending@example.com", is_active=False)
        verification = EmailVerificationToken.objects.create(user=pending, token="verification")
        magic = magic_links.issue(self.user)
        participant = ParticipantFactory(user=None, email="onboard@example.com")
        link = onboarding.get_or_create_for_participant(participant)
        requests = [
            (VERIFY, {"token": verification.token}),
            (MAGIC, {"token": magic.token}),
            (ONBOARD, {"prefix": link.prefix, "s": link.secret}),
        ]
        for url, payload in requests:
            self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)
        for instance in (pending, verification, magic, participant, link):
            instance.refresh_from_db()
        self.assertFalse(pending.is_active)
        self.assertIsNone(verification.consumed_at)
        self.assertIsNone(magic.consumed_at)
        self.assertIsNone(participant.user_id)
        self.assertIsNone(link.last_used_at)
        for url, payload in requests:
            with self.subTest(url=url):
                self.client = APIClient(enforce_csrf_checks=True)
                secret = self.bootstrap()
                self.assert_signed_in(self.client.post(url, payload, format="json"), secret)

    def test_passkey_and_recovery_code_survive_csrf_rejection(self):
        account = APIClient(enforce_csrf_checks=True)
        authenticate(account, self.user)
        authenticator = SoftAuthenticator()
        recovery_code = register_passkey(account, authenticator).data["recovery_codes"][0]
        secret = self.bootstrap()
        challenge = self.client.post(LOGIN, self.password, format="json")
        self.assertFalse(challenge.cookies)
        factor = {"mfa_token": challenge.data["mfa_token"], "code": recovery_code}
        options = self.client.post(AUTH_BEGIN_URL, {}, format="json").data
        assertion = {"credential": authenticator.assert_(options)}
        for url, data in ((MFA, factor), (AUTH_COMPLETE_URL, assertion)):
            with self.subTest(url=url):
                self.client.credentials()
                self.assertEqual(self.client.post(url, data, format="json").status_code, 403)
                self.client.credentials(HTTP_X_CSRFTOKEN=secret)
                self.assert_signed_in(self.client.post(url, data, format="json"), secret)
                self.client = APIClient(enforce_csrf_checks=True)
                secret = self.bootstrap()

    @override_settings(SESSION_COOKIE_SECURE=False)
    def test_oauth_requires_csrf_and_the_browser_that_received_the_callback(self):
        make_provider()
        self.assertEqual(self.client.post(OAUTH_LOGIN, {}, format="json").status_code, 403)
        self.assertFalse(OAuthState.objects.exists())
        secret = self.bootstrap()
        started = self.client.post(OAUTH_LOGIN, {}, format="json")
        self.assertIn(OAUTH_BINDING_COOKIE, started.cookies)
        state = redirect_state(started)
        profile = {"sub": "uid", "email": "oauth@example.com", "email_verified": True}
        with fake_provider_http({"access_token": "at"}, profile):
            callback = self.client.get("/api/v1/auth/oauth/callback/testidp/", {"state": state, "code": "c"})
        code = parse_qs(urlsplit(callback.url).query)["code"][0]
        self.assertTrue(callback.url.endswith(f"?code={code}"))
        name = oauth_exchange_cookie_name(code)
        cookie = callback.cookies[name]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["path"], EXCHANGE)
        self.assertEqual(cookie["max-age"], 60)
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertFalse(cookie["secure"])
        self.client.credentials()
        self.assertEqual(self.client.post(EXCHANGE, {"code": code}, format="json").status_code, 403)
        other = APIClient(enforce_csrf_checks=True)
        other.credentials(HTTP_X_CSRFTOKEN=other.get(BOOTSTRAP).data["csrfToken"])
        self.assertEqual(other.post(EXCHANGE, {"code": code}, format="json").status_code, 400)
        other.cookies[name] = "invalid"
        self.assertEqual(other.post(EXCHANGE, {"code": code}, format="json").status_code, 400)
        self.assertTrue(OAuthExchangeCode.objects.filter(code_hash=hash_secret(code)).exists())
        self.client.credentials(HTTP_X_CSRFTOKEN=secret)
        self.assert_signed_in(self.client.post(EXCHANGE, {"code": code}, format="json"), secret)
        self.assertFalse(OAuthExchangeCode.objects.exists())


def _cookie_client(user, csrf_token=None):
    # enforce_csrf_checks=True is load-bearing: without it APIClient sets
    # _dont_enforce_csrf_checks and our negative tests would spuriously pass.
    client = APIClient(enforce_csrf_checks=True)
    refresh = RefreshToken.for_user(user)
    client.cookies[ACCESS_COOKIE] = str(refresh.access_token)
    client.cookies[REFRESH_COOKIE] = str(refresh)
    if csrf_token is not None:
        client.cookies[settings.CSRF_COOKIE_NAME] = csrf_token
        client.credentials(HTTP_X_CSRFTOKEN=csrf_token)
    return client


class CookieCsrfTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="csrf_user", password="pass1234", role=UserRole.USER)
        self.token = "a" * 32

    def test_safe_method_no_csrf_needed(self):
        resp = _cookie_client(self.user).get("/api/v1/auth/me/")
        self.assertEqual(resp.status_code, 200)

    def test_cookie_post_without_csrf_forbidden(self):
        resp = _cookie_client(self.user).post(
            "/api/v1/auth/me/change-password/",
            _PW,
            format="json",
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("CSRF", str(resp.data))

    def test_cookie_present_header_missing_forbidden(self):
        # Classic axios misconfig: csrftoken cookie set but header not sent
        client = _cookie_client(self.user, self.token)
        client.credentials()  # clear header, keep cookie
        resp = client.post(
            "/api/v1/auth/me/change-password/",
            _PW,
            format="json",
        )
        self.assertEqual(resp.status_code, 403)

    def test_cookie_post_invalid_csrf_forbidden(self):
        client = _cookie_client(self.user, self.token)
        client.credentials(HTTP_X_CSRFTOKEN="wrong" + self.token)
        resp = client.post(
            "/api/v1/auth/me/change-password/",
            _PW,
            format="json",
        )
        self.assertEqual(resp.status_code, 403)

    def test_cookie_post_valid_csrf_succeeds(self):
        resp = _cookie_client(self.user, self.token).post(
            "/api/v1/auth/me/change-password/",
            _PW,
            format="json",
        )
        self.assertEqual(resp.status_code, 200)

    def test_bearer_no_csrf_needed(self):
        client = APIClient(enforce_csrf_checks=True)
        authenticate(client, self.user)
        resp = client.post(
            "/api/v1/auth/me/change-password/",
            _PW,
            format="json",
        )
        self.assertEqual(resp.status_code, 200)

    def test_api_key_no_csrf_needed(self):
        # change-password is not on the API-key allowlist, so it would 403 either way.
        # Use a write the key is allowed to do (vat-rates) to prove CSRF is skipped.
        admin = User.objects.create_user(username="csrf_admin", password="pass1234", role=UserRole.ADMIN)
        full_key, prefix, hashed = generate_key()

        ApiKey.objects.create(
            user=admin, name="test", prefix=prefix, hashed_key=hashed, expires_at=timezone.now() + timedelta(days=1)
        )
        client = APIClient(enforce_csrf_checks=True)
        client.credentials(HTTP_AUTHORIZATION=f"Api-Key {full_key}")
        clear_vat_rates()
        resp = client.post(
            "/api/v1/auth/vat-rates/",
            {"rate": "0.0810", "valid_from": "2030-01-01"},
            format="json",
        )
        self.assertEqual(resp.status_code, 201)

    def test_login_sets_csrf_cookie(self):
        User.objects.create_user(username="login_csrf", password="pass1234", role=UserRole.USER, email="login_csrf@example.com")
        resp = APIClient().post("/api/v1/auth/token/", {"username": "login_csrf", "password": "pass1234"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(settings.CSRF_COOKIE_NAME, resp.cookies)

    def test_refresh_needs_csrf_and_reissues_cookie(self):
        client = APIClient()
        User.objects.create_user(username="refresh_csrf", password="pass1234", role=UserRole.USER, email="refresh_csrf@example.com")
        login = client.post("/api/v1/auth/token/", {"username": "refresh_csrf", "password": "pass1234"}, format="json")
        csrf_token = login.cookies[settings.CSRF_COOKIE_NAME].value

        bare = APIClient(enforce_csrf_checks=True)
        bare.cookies[REFRESH_COOKIE] = login.cookies[REFRESH_COOKIE].value
        self.assertEqual(bare.post("/api/v1/auth/token/refresh/").status_code, 403)

        ok = APIClient(enforce_csrf_checks=True)
        ok.cookies[REFRESH_COOKIE] = login.cookies[REFRESH_COOKIE].value
        ok.cookies[settings.CSRF_COOKIE_NAME] = csrf_token
        ok.credentials(HTTP_X_CSRFTOKEN=csrf_token)
        resp = ok.post("/api/v1/auth/token/refresh/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(settings.CSRF_COOKIE_NAME, resp.cookies)
