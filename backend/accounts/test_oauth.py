"""Test OAuth and OIDC with simulated provider responses.

Stub transport and public DNS separately so address validation still runs.
"""

import base64
import hashlib
import io
import json
import socket
import ssl
import urllib.error
from contextlib import contextmanager
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.core import mail
from django.db import close_old_connections, connection, connections
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from testing.reauth import sensitive
from rest_framework.test import APIClient

from audit.models import AuditActionCategory, AuditEvent, AuditEventStatus
from config.logging import SafeFormatter
from testing.helpers import authenticate as auth, bind_oauth_exchange, make_user
from testing.outbound import dns_answer, mock_http, sent_bytes

from .api_keys import hash_secret
from .cookies import OAUTH_BINDING_COOKIE
from .models import (
    OAuthExchangeCode,
    OAuthProvider,
    OAuthState,
    SocialAccount,
    User,
    UserRole,
)
from .views_oauth import _browser_binding, _pkce_challenge

FRONTEND = "http://localhost:5173"
PROVIDERS_PUBLIC = "/api/v1/auth/oauth/providers/"
PROVIDERS_CONFIG = "/api/v1/auth/oauth/providers/config/"
SOCIAL_ACCOUNTS = "/api/v1/auth/me/social-accounts/"


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


PUBLIC_DNS = dns_answer("93.184.216.34")


@contextmanager
def fake_provider_http(*payloads):
    """Return ``payloads`` in order, one per opener.open() call."""
    responses = iter(payloads)

    def _open(opener, request, data=None, timeout=None):
        return _FakeResponse(json.dumps(next(responses)).encode())

    with (
        patch("urllib.request.OpenerDirector.open", _open),
        patch("config.net.socket.getaddrinfo", return_value=PUBLIC_DNS),
    ):
        yield


def _simultaneously(*operations):
    barrier = Barrier(len(operations))

    def run(operation):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return operation()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=len(operations)) as executor:
        return list(executor.map(run, operations))


def redirect_state(response):
    return parse_qs(urlsplit(response.data["redirect_url"]).query)["state"][0]


def make_provider(name="testidp", *, enabled=True, **overrides) -> OAuthProvider:
    return OAuthProvider.objects.create(
        name=name,
        client_id="client-id",
        client_secret="super-secret",
        authorization_url="https://idp.example/authorize",
        token_url="https://idp.example/token",
        userinfo_url="https://idp.example/userinfo",
        redirect_url="https://app.example/callback",
        enabled=enabled,
        **overrides,
    )


class OAuthEndpointSafetyTests(SimpleTestCase):
    def setUp(self):
        self.provider = OAuthProvider(
            token_url="https://idp.example/token", userinfo_url="https://idp.example/userinfo",
            client_id="client", client_secret="secret",
        )

    def _call(self, endpoint):
        from .views_oauth import _exchange_code_for_tokens, _fetch_user_info

        if endpoint == "token_url":
            return _exchange_code_for_tokens(self.provider, "code", "v" * 43)
        return _fetch_user_info(self.provider, "access-token")

    @override_settings(DEBUG=False, OAUTH_ALLOW_PRIVATE_HOSTS=False)
    def test_connections_preserve_tls_hostname(self):
        for endpoint, path in (("token_url", "token"), ("userinfo_url", "userinfo")):
            setattr(self.provider, endpoint, f"https://idp.example:8443/{path}")
            self.provider.client_secret = "secret"
            with self.subTest(endpoint=endpoint), mock_http(
                b'HTTP/1.1 200 OK\r\n\r\n{"result": "ok"}',
                dns=[dns_answer("93.184.216.34", port=8443)],
                proxies={"https": "http://proxy.example", "no": "idp.example:8443"},
            ) as (resolve, sockets, tls):
                self.assertEqual(self._call(endpoint), {"result": "ok"})
                resolve.assert_called_once_with("idp.example", 8443, type=socket.SOCK_STREAM)
                sock, = sockets
                sock.connect.assert_called_once_with(("93.184.216.34", 8443))
                sock.settimeout.assert_called_with(10)
                tls.assert_called_once()
                context = tls.call_args.args[0]
                self.assertTrue(context.check_hostname)
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
                self.assertEqual(tls.call_args.kwargs["server_hostname"], "idp.example")
                request = sent_bytes(sock)
                self.assertIn(b"\r\nHost: idp.example:8443\r\n", request)
                if endpoint == "token_url":
                    self.assertTrue(request.startswith(b"POST /token "))
                    self.assertIn(b"client_secret=secret", request)
                    self.assertIn(b"code_verifier=" + b"v" * 43, request)
                else:
                    self.assertTrue(request.startswith(b"GET /userinfo "))
                    self.assertIn(b"Authorization: Bearer access-token\r\n", request)

    @override_settings(OAUTH_ALLOW_PRIVATE_HOSTS=False)
    def test_private_endpoints_are_refused_before_any_request(self):
        for endpoint in ("token_url", "userinfo_url"):
            with self.subTest(endpoint=endpoint), mock_http(dns=[dns_answer("93.184.216.34", "10.0.0.5")]):
                with self.assertRaises(ValueError):
                    self._call(endpoint)

    @override_settings(DEBUG=False, OAUTH_ALLOW_PRIVATE_HOSTS=True)
    def test_private_endpoints_are_reachable_when_the_operator_opts_in(self):
        for endpoint in ("token_url", "userinfo_url"):
            with self.subTest(endpoint=endpoint), mock_http(
                b"HTTP/1.1 200 OK\r\n\r\n{}", dns=[dns_answer("10.0.0.5")],
            ) as (resolve, sockets, tls):
                self.assertEqual(self._call(endpoint), {})
                resolve.assert_called_once()
                sockets[0].connect.assert_called_once_with(("10.0.0.5", 443))
                self.assertEqual(tls.call_args.kwargs["server_hostname"], "idp.example")

    @override_settings(DEBUG=False, OAUTH_ALLOW_PRIVATE_HOSTS=True)
    def test_private_host_opt_in_does_not_authorize_an_outbound_proxy(self):
        for endpoint in ("token_url", "userinfo_url"):
            with self.subTest(endpoint=endpoint), mock_http(
                dns=[dns_answer("10.0.0.5")], proxies={"https": "http://proxy.example", "no": "other.example"},
            ):
                with self.assertRaisesRegex(urllib.error.URLError, "NO_PROXY"):
                    self._call(endpoint)

    @override_settings(DEBUG=True, OAUTH_ALLOW_PRIVATE_HOSTS=False)
    def test_debug_http_uses_the_checked_address_and_default_port(self):
        self.provider.token_url = "http://idp.example/token"
        self.provider.client_secret = "secret"
        with mock_http(
            b"HTTP/1.1 200 OK\r\n\r\n{}", dns=[dns_answer("93.184.216.34", port=80)],
            proxies={"https": "http://proxy.example"},
        ) as (resolve, sockets, tls):
            self.assertEqual(self._call("token_url"), {})
            resolve.assert_called_once_with("idp.example", 80, type=socket.SOCK_STREAM)
            sockets[0].connect.assert_called_once_with(("93.184.216.34", 80))
            tls.assert_not_called()

    @override_settings(DEBUG=False, OAUTH_ALLOW_PRIVATE_HOSTS=True)
    def test_http_endpoints_are_refused_in_production_before_any_request(self):
        for endpoint in ("token_url", "userinfo_url"):
            with self.subTest(endpoint=endpoint), patch("urllib.request.OpenerDirector.open") as transport:
                setattr(self.provider, endpoint, "http://idp.example/endpoint")
                self.provider.client_secret = "secret"
                with self.assertRaises(ValueError):
                    self._call(endpoint)
                transport.assert_not_called()

    def test_redirects_do_not_send_a_second_request_or_forward_credentials(self):
        for endpoint in ("token_url", "userinfo_url"):
            with self.subTest(endpoint=endpoint), mock_http(
                b"HTTP/1.1 302 Found\r\nLocation: https://other.example/moved\r\n\r\n", dns=[PUBLIC_DNS],
            ) as (resolve, sockets, tls):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    self._call(endpoint)
                self.assertEqual(caught.exception.code, 302)
                resolve.assert_called_once()
                sockets[0].connect.assert_called_once_with(("93.184.216.34", 443))
                tls.assert_called_once()

    def test_token_url_cannot_override_the_verifier(self):
        self.provider.token_url += "?tenant=one&code%5Fverifier="
        with patch("accounts.views_oauth._open_oauth_json") as send:
            with self.assertRaisesRegex(ValueError, "code verifier"):
                self._call("token_url")
        send.assert_not_called()

    def test_non_object_json_is_refused(self):
        for endpoint in ("token_url", "userinfo_url"):
            for value in ([], None, "profile", 42):
                with self.subTest(endpoint=endpoint, value=value), fake_provider_http(value):
                    with self.assertRaisesRegex(ValueError, "JSON object"):
                        self._call(endpoint)

    def test_response_size_is_bounded(self):
        from .views_oauth import MAX_OAUTH_RESPONSE_BYTES

        for endpoint in ("token_url", "userinfo_url"):
            response = _FakeResponse(b" " * (MAX_OAUTH_RESPONSE_BYTES + 100))
            with (
                self.subTest(endpoint=endpoint),
                patch("config.net.socket.getaddrinfo", return_value=PUBLIC_DNS),
                patch("urllib.request.OpenerDirector.open", return_value=response),
                patch.object(response, "read", wraps=response.read) as read,
            ):
                with self.assertRaisesRegex(ValueError, "size limit"):
                    self._call(endpoint)
                read.assert_called_once_with(MAX_OAUTH_RESPONSE_BYTES + 1)


def _link_login(user):
    if user is None:
        return None
    from .jwt_utils import make_jwt_for_user

    make_jwt_for_user(user)
    return user.browser_sessions.latest("started_at").pk


class OAuthTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.provider = make_provider()

    def callback(self, **params):
        return self.client.get(self.callback_url(), params)

    def start_state(self, state="state-token", *, user=None, binding="browser-binding"):
        """Create a state row and give this client its matching binding."""
        if user:
            auth(self.client, user)
            # Give the test a predictable state while exercising real link authorization.
            with patch("accounts.views_oauth.secrets") as random:
                random.token_urlsafe.side_effect = [state, binding]
                response = sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/")
            self.assertEqual(response.status_code, 200, response.data)
            row = OAuthState.objects.get(state_hash=hash_secret(state))
            row.state = redirect_state(response)
            return row
        row = OAuthState.objects.create(
            state=state, provider=self.provider, user=user,
            session_version=user.session_version if user else None,
            binding=_browser_binding(self.provider, state, binding),
            login_id=_link_login(user),
        )
        self.client.cookies[OAUTH_BINDING_COOKIE] = binding
        return row

    def callback_url(self):
        return f"/api/v1/auth/oauth/callback/{self.provider.name}/"


class ProviderListingTests(OAuthTestCase):
    def test_public_listing_never_exposes_client_credentials(self):
        """This endpoint is AllowAny and feeds the login page."""
        resp = self.client.get(PROVIDERS_PUBLIC)

        self.assertEqual(resp.status_code, 200)
        serialised = json.dumps(resp.data)
        self.assertNotIn("super-secret", serialised)
        self.assertNotIn("client_secret", serialised)
        self.assertNotIn("client_id", serialised)

    def test_public_listing_hides_disabled_providers(self):
        make_provider("disabled", enabled=False)

        resp = self.client.get(PROVIDERS_PUBLIC)

        self.assertEqual([p["name"] for p in resp.data], ["testidp"])

    def test_provider_config_is_admin_only(self):
        for role, expected in ((UserRole.ADMIN, 200), (UserRole.USER, 403)):
            with self.subTest(role=role):
                auth(self.client, make_user(f"cfg_{role}", role))
                self.assertEqual(self.client.get(PROVIDERS_CONFIG).status_code, expected)

    def test_provider_config_rejects_anonymous(self):
        self.client.credentials()

        self.assertEqual(self.client.get(PROVIDERS_CONFIG).status_code, 401)


class InitiateTests(OAuthTestCase):
    def test_login_initiate_is_public_and_mints_a_state_token(self):
        resp = self.client.post(f"/api/v1/auth/oauth/login/{self.provider.name}/", {}, format="json")

        self.assertEqual(resp.status_code, 200)
        state = OAuthState.objects.get()
        self.assertIsNone(state.user, "a login flow must not be bound to a user")
        self.assertEqual(state.state_hash, hash_secret(redirect_state(resp)))
        self.assertTrue(resp.data["redirect_url"].startswith(self.provider.authorization_url))
        self.assertIn(OAUTH_BINDING_COOKIE, resp.cookies)

    def test_link_initiate_binds_the_state_to_the_caller(self):
        user = make_user("linker", UserRole.USER)
        auth(self.client, user)

        resp = sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(OAuthState.objects.get().user, user)

    def test_link_initiate_requires_authentication(self):
        self.client.credentials()

        self.assertEqual(sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/").status_code, 401)

    def test_unknown_or_disabled_provider_is_404(self):
        make_provider("switched-off", enabled=False)

        self.assertEqual(self.client.post("/api/v1/auth/oauth/login/nope/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/v1/auth/oauth/login/switched-off/", {}, format="json").status_code, 404)


class OAuthPkceTests(OAuthTestCase):
    def initiate(self, flow="login"):
        url = f"/api/v1/auth/oauth/{flow}/{self.provider.name}/"
        response = sensitive(self.client, url) if flow == "link" else self.client.post(url, {}, format="json")
        self.assertEqual(response.status_code, 200)
        params = parse_qs(urlsplit(response.data["redirect_url"]).query, keep_blank_values=True)
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertNotIn("code_verifier", {key.lower() for key in params})
        challenge, = params["code_challenge"]
        self.assertRegex(challenge, r"^[A-Za-z0-9_-]{43}$")
        return response, params

    def test_rfc_7636_appendix_b(self):
        self.assertEqual(
            _pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
            "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
        )

    def assert_token_request(self, token, params, code):
        self.assertEqual(token.full_url, self.provider.token_url)
        self.assertEqual(token.get_method(), "POST")
        self.assertEqual(token.get_header("Content-type"), "application/x-www-form-urlencoded")
        form = parse_qs(token.data.decode(), keep_blank_values=True)
        verifier, = form.pop("code_verifier")
        self.assertRegex(verifier, r"^[A-Za-z0-9_-]{43}$")
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        self.assertEqual(params["code_challenge"], [base64.urlsafe_b64encode(digest).decode().rstrip("=")])
        self.assertEqual(form, {
            "grant_type": ["authorization_code"], "code": [code],
            "client_id": params["client_id"], "redirect_uri": params["redirect_uri"],
            "client_secret": [self.provider.client_secret],
        })
        return verifier

    def test_login_and_link_redeem_only_their_own_s256_code(self):
        self.provider.authorization_url += "?tenant=one&code_challenge_method=plain&code_challenge=old&Code_Verifier=old"
        self.provider.save()
        owner = make_user("pkce_owner")
        SocialAccount.objects.create(provider=self.provider, user=owner, uid="login-sub")
        linker = make_user("pkce_linker")
        verifiers = set()
        for flow in ("login", "link"):
            with self.subTest(flow=flow):
                if flow == "link":
                    auth(self.client, linker)
                start, params = self.initiate(flow)
                state = OAuthState.objects.get()
                self.assertEqual(params["tenant"], ["one"])
                self.assertEqual(hash_secret(params["state"][0]), state.state_hash)
                self.assertEqual(params["client_id"], [self.provider.client_id])
                self.assertEqual(params["redirect_uri"], [self.provider.redirect_url])
                with patch("accounts.views_oauth._open_oauth_json", side_effect=[
                    {"access_token": "provider-token"}, {"sub": f"{flow}-sub"},
                ]) as provider:
                    result = self.callback(state=params["state"][0], code=f"{flow}-code")

                token, profile = [call.args[0] for call in provider.call_args_list]
                verifier = self.assert_token_request(token, params, f"{flow}-code")
                self.assertNotIn(verifier, verifiers)
                verifiers.add(verifier)
                self.assertEqual(profile.full_url, self.provider.userinfo_url)
                self.assertIsNone(profile.data)
                self.assertEqual(profile.get_header("Authorization"), "Bearer provider-token")
                for public in (start.data, start.cookies, result.url, result.cookies, state.__dict__,
                               token.headers, profile.headers, list(AuditEvent.objects.values())):
                    self.assertNotIn(verifier, str(public))
                self.assertFalse(OAuthState.objects.exists())
                if flow == "login":
                    self.assertTrue(result.url.startswith(f"{FRONTEND}/oauth/callback?code="))
                    self.assertEqual(OAuthExchangeCode.objects.get().user, owner)
                else:
                    self.assertEqual(result.url, f"{FRONTEND}/account?oauth_linked=true")
                    self.assertEqual(SocialAccount.objects.get(uid="link-sub").user, linker)
                    self.assertFalse(OAuthExchangeCode.objects.filter(user=linker).exists())

    def test_provider_refuses_a_code_from_another_attempt_without_retry_or_disclosure(self):
        auth(self.client, make_user("pkce_switch"))
        for flow in ("login", "link"):
            with self.subTest(flow=flow):
                _, first = self.initiate(flow)
                _, second = self.initiate(flow)
                self.assertNotEqual(first["code_challenge"], second["code_challenge"])
                state, = second["state"]

                def reject(request):
                    # Even an exception that echoes the whole request must stay private.
                    raise urllib.error.HTTPError(request.full_url, 400, request.data.decode(), {}, None)

                with (
                    patch("accounts.views_oauth._open_oauth_json", side_effect=reject) as provider,
                    self.assertLogs("accounts.views_oauth", level="ERROR") as logs,
                ):
                    result = self.callback(state=state, code="first-code")
                    replay = self.callback(state=state, code="second-code")
                provider.assert_called_once()
                verifier = self.assert_token_request(provider.call_args.args[0], second, "first-code")
                self.assertEqual(result.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")
                self.assertEqual(replay.url, f"{FRONTEND}/login?oauth_error=invalid_state")
                self.assertEqual(OAuthState.objects.get().state_hash, hash_secret(first["state"][0]))
                OAuthState.objects.all().delete()
                self.assertFalse(SocialAccount.objects.exists())
                self.assertFalse(OAuthExchangeCode.objects.exists())
                self.assertEqual(User.objects.count(), 1)
                record, = logs.records
                self.assertIsNone(record.exc_info)
                self.assertEqual(record.exception_class, urllib.error.HTTPError)
                line = SafeFormatter("json").format(record)
                document = json.loads(line)
                self.assertEqual(document["error"]["code"], "oauth_token_request")
                self.assertEqual(document["http"]["response"]["status_code"], 400)
                for output in (logs.output, line, list(AuditEvent.objects.values())):
                    self.assertNotIn(verifier, str(output))

    def test_token_error_even_with_an_access_token_stops_before_userinfo(self):
        _, params = self.initiate()
        with (
            patch("accounts.views_oauth._open_oauth_json", return_value={
                "error": "invalid_grant", "access_token": "unexpected",
            }) as provider,
            self.assertLogs("accounts.views_oauth", level="ERROR") as logs,
        ):
            result = self.callback(state=params["state"][0], code="rejected")
        provider.assert_called_once()
        line = SafeFormatter("json").format(logs.records[0])
        self.assertEqual(json.loads(line)["error"]["code"], "oauth_token_response")
        self.assertEqual(result.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")
        self.assertFalse(OAuthState.objects.exists())
        self.assertFalse(User.objects.exists())

    def test_legacy_browser_binding_never_redeems_even_with_the_correct_cookie(self):
        for user in (None, make_user("pkce_legacy")):
            with self.subTest(user=user):
                row = self.start_state(user=user)
                OAuthState.objects.filter(pk=row.pk).update(binding=hash_secret("browser-binding"))
                with patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
                    result = self.callback(state=row.state, code="legacy")
                self.assertEqual(result.url, f"{FRONTEND}/login?oauth_error=invalid_state")
                exchange.assert_not_called()
                self.assertFalse(OAuthState.objects.exists())

    def test_changed_provider_binding_stops_before_exchange(self):
        for field, replacement in (
            ("client_id", "different"), ("redirect_url", "https://app.example/new"),
            ("token_url", "https://other.example/token"), ("userinfo_url", "https://other.example/profile"),
            ("authorization_url", "https://other.example/auth"), ("enabled", False),
        ):
            with self.subTest(field=field), patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
                _, params = self.initiate()
                OAuthProvider.objects.filter(pk=self.provider.pk).update(**{field: replacement})
                result = self.callback(state=params["state"][0], code="changed")
                self.assertEqual(result.url, f"{FRONTEND}/login?oauth_error=invalid_state")
                exchange.assert_not_called()
                self.assertFalse(OAuthState.objects.exists())
                self.provider.save()
        self.assertTrue(AuditEvent.objects.filter(
            action_type="oauth.login_failed", metadata_json__reason="provider_disabled",
        ).exists())

    @patch("accounts.views_oauth._open_oauth_json")
    def test_expired_or_rekeyed_transaction_never_reconstructs_a_verifier(self, provider):
        auth(self.client, make_user("pkce_expiry"))
        for flow in ("login", "link"):
            with self.subTest(flow=flow):
                _, params = self.initiate(flow)
                started = OAuthState.objects.get().created_at
                with patch("accounts.models.timezone") as clock, patch("accounts.views_oauth._pkce_verifier") as derive:
                    # The attempt is still valid at lookup but expires while the DELETE waits.
                    clock.now.side_effect = lambda: started if OAuthState.objects.exists() else started + OAuthState.TTL
                    result = self.callback(state=params["state"][0], code="expired")
                self.assertEqual(result.url, f"{FRONTEND}/login?oauth_error=state_expired")
                derive.assert_not_called()
                _, params = self.initiate(flow)
                with override_settings(SECRET_KEY="changed"), patch("accounts.views_oauth._pkce_verifier") as derive:
                    result = self.callback(state=params["state"][0], code="rekeyed")
                self.assertEqual(result.url, f"{FRONTEND}/login?oauth_error=invalid_state")
                derive.assert_not_called()
                self.assertFalse(OAuthState.objects.exists())
                provider.assert_not_called()


class OAuthStateBindingTests(OAuthTestCase):
    """Callbacks must come from the browser that started the flow."""

    PROFILE = {"sub": "uid-bound", "email": "bound@example.com", "email_verified": True}

    def initiate(self, client=None):
        return (client or self.client).post(f"/api/v1/auth/oauth/login/{self.provider.name}/", {}, format="json")

    def assert_refused(self, response):
        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=invalid_state")
        self.assertNotIn("openzev_access", response.cookies)
        self.assertNotIn("openzev_refresh", response.cookies)
        self.assertFalse(OAuthExchangeCode.objects.exists(), "no session may be issued")
        self.assertFalse(SocialAccount.objects.exists(), "no identity may be linked")
        self.assertFalse(OAuthState.objects.exists(), "the attempt is consumed")

    def test_binding_cookie_attributes(self):
        for debug in (True, False):
            with self.subTest(debug=debug), override_settings(DEBUG=debug, SESSION_COOKIE_SECURE=not debug):
                cookies = self.initiate().cookies
                cookie = cookies[OAUTH_BINDING_COOKIE if debug else "__Host-openzev_oauth_binding"]

                self.assertTrue(cookie["httponly"])
                self.assertFalse(cookie["domain"])
                self.assertEqual(cookie["samesite"], "Lax")
                self.assertEqual(cookie["path"], "/api/v1/auth/oauth/callback/" if debug else "/")
                self.assertEqual(cookie["max-age"], 600)
                self.assertEqual(bool(cookie.get("secure")), not debug)
                if not debug:
                    self.assertEqual(cookies[OAUTH_BINDING_COOKIE]["max-age"], 0)
                    self.assertEqual(cookies[OAUTH_BINDING_COOKIE]["path"], "/api/v1/auth/oauth/callback/")

    def test_binding_is_stored_as_a_versioned_digest(self):
        response = self.initiate()
        raw = response.cookies[OAUTH_BINDING_COOKIE].value
        row = OAuthState.objects.get()

        self.assertNotEqual(row.binding, raw)
        self.assertEqual(row.binding, _browser_binding(self.provider, redirect_state(response), raw))
        self.assertNotEqual(row.binding, hash_secret(raw))

    @override_settings(SESSION_COOKIE_SECURE=True)
    def test_the_initiating_browser_completes_the_flow(self):
        state = redirect_state(self.initiate())

        with fake_provider_http({"access_token": "at"}, self.PROFILE):
            response = self.callback(code="c", state=state)

        self.assertTrue(response.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertTrue(OAuthExchangeCode.objects.filter(user__email="bound@example.com").exists())
        self.assertNotIn(OAUTH_BINDING_COOKIE, response.cookies)
        self.assertNotIn("__Host-openzev_oauth_binding", response.cookies)
        code = parse_qs(urlsplit(response.url).query)["code"][0]
        proof = response.cookies[f"__Host-openzev_oauth_exchange_{hash_secret(code)}"]
        self.assertTrue(proof["secure"])
        self.assertTrue(proof["httponly"])
        self.assertFalse(proof["domain"])
        self.assertEqual(proof["path"], "/")

    def test_a_callback_from_another_client_is_refused(self):
        attacker = APIClient()
        state = redirect_state(self.initiate(attacker))
        victim = APIClient()

        with patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
            response = victim.get(self.callback_url(), {"code": "c", "state": state})

        self.assert_refused(response)
        exchange.assert_not_called()

    def test_a_binding_belonging_to_a_different_attempt_is_refused(self):
        self.start_state("first", binding="first-binding")
        self.start_state("second", binding="second-binding")
        # Present an older attempt's binding against the newer state.
        self.client.cookies[OAUTH_BINDING_COOKIE] = "first-binding"

        with patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
            response = self.callback(code="c", state="second")

        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=invalid_state")
        exchange.assert_not_called()
        self.assertFalse(OAuthState.objects.filter(state_hash=hash_secret("second")).exists())
        self.assertTrue(OAuthState.objects.filter(state_hash=hash_secret("first")).exists(),
                        "only the presented attempt is consumed")
        self.assertFalse(OAuthExchangeCode.objects.exists())
        self.assertFalse(SocialAccount.objects.exists())

    def test_an_older_callback_preserves_the_latest_attempt(self):
        user = make_user("latest_oauth_attempt", UserRole.USER)
        auth(self.client, user)
        SocialAccount.objects.create(user=user, provider=self.provider, uid=self.PROFILE["sub"])
        for flow in ("login", "link"):
            with self.subTest(flow=flow):
                url = f"/api/v1/auth/oauth/{flow}/{self.provider.name}/"

                def initiate():
                    if flow == "link":
                        return sensitive(self.client, url, {})
                    return self.client.post(url, {}, format="json")

                first = initiate()
                self.assertEqual(first.status_code, 200)
                older = OAuthState.objects.get()
                latest = initiate()
                self.assertEqual(latest.status_code, 200)

                refused = self.callback(code="old-code", state=redirect_state(first))

                self.assertEqual(refused.url, f"{FRONTEND}/login?oauth_error=invalid_state")
                self.assertNotIn(OAUTH_BINDING_COOKIE, refused.cookies)
                self.assertFalse(OAuthState.objects.filter(pk=older.pk).exists())
                with fake_provider_http({"access_token": "at"}, {**self.PROFILE, "email": user.email}):
                    response = self.callback(code="current-code", state=redirect_state(latest))
                if flow == "login":
                    self.assertTrue(response.url.startswith(f"{FRONTEND}/oauth/callback?code="))
                else:
                    self.assertEqual(response.url, f"{FRONTEND}/account?oauth_linked=true")

    def test_unrelated_callbacks_preserve_the_current_attempt(self):
        for params in ({"error": "access_denied"}, {}, {"code": "c", "state": "unknown"}):
            with self.subTest(params=params):
                state = redirect_state(self.initiate())

                unrelated = self.callback(**params)

                self.assertNotIn(OAUTH_BINDING_COOKIE, unrelated.cookies)
                with fake_provider_http({"access_token": "at"}, self.PROFILE):
                    response = self.callback(code="c", state=state)
                self.assertTrue(response.url.startswith(f"{FRONTEND}/oauth/callback?code="))

    def test_inflight_callback_preserves_a_new_login(self):
        older = redirect_state(self.initiate())
        newer = []

        def exchange(*args):
            newer.append(redirect_state(self.initiate()))
            return {"access_token": "at"}

        with patch("accounts.views_oauth._exchange_code_for_tokens", side_effect=exchange), patch(
            "accounts.views_oauth._fetch_user_info", return_value=self.PROFILE,
        ):
            completed = self.callback(code="old-code", state=older)

        self.assertTrue(completed.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertNotIn(OAUTH_BINDING_COOKIE, completed.cookies)
        self.assertEqual(OAuthState.objects.get().binding, _browser_binding(
            self.provider, newer[0], self.client.cookies[OAUTH_BINDING_COOKIE].value,
        ))
        with fake_provider_http({"access_token": "at"}, self.PROFILE):
            response = self.callback(code="new-code", state=newer[0])
        self.assertTrue(response.url.startswith(f"{FRONTEND}/oauth/callback?code="))

    def test_a_racing_callback_cannot_consume_the_same_state_twice(self):
        user = make_user("state_race", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid=self.PROFILE["sub"], user=user)
        state = self.start_state()
        other = APIClient()
        other.cookies[OAUTH_BINDING_COOKIE] = "browser-binding"
        responses = []
        filter_states = OAuthState.objects.filter

        # Interrupt after the initial lookup, just before the atomic DELETE.
        with patch.object(OAuthState.objects, "filter") as claim, patch(
            "accounts.views_oauth._exchange_code_for_tokens", return_value={"access_token": "at"},
        ) as exchange, patch("accounts.views_oauth._fetch_user_info", return_value=self.PROFILE):
            def race(**kwargs):
                claim.side_effect = filter_states
                responses.append(other.get(self.callback_url(), {"code": "other", "state": state.state}))
                return filter_states(**kwargs)
            claim.side_effect = race
            refused = self.callback(code="c", state=state.state)

        self.assertTrue(responses[0].url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertEqual(refused.url, f"{FRONTEND}/login?oauth_error=invalid_state")
        exchange.assert_called_once()
        self.assertEqual(OAuthExchangeCode.objects.count(), 1)

    def test_refusals_name_the_binding_problem_for_triage(self):
        """Each refusal reason is distinguishable in the audit trail."""
        for binding, present, expected in (
            ("browser-binding", None, "state_binding_missing"),
            ("browser-binding", "wrong", "state_not_bound"),
            ("", "browser-binding", "state_binding_unset"),
        ):
            with self.subTest(expected=expected):
                if binding:
                    self.start_state("bound", binding=binding)
                else:
                    OAuthState.objects.create(state="bound", provider=self.provider)
                if present is None:
                    del self.client.cookies[OAUTH_BINDING_COOKIE]
                else:
                    self.client.cookies[OAUTH_BINDING_COOKIE] = present

                with patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
                    response = self.callback(code="c", state="bound")

                self.assert_refused(response)
                exchange.assert_not_called()
                event = AuditEvent.objects.get(
                    action_type="oauth.login_failed", metadata_json__reason=expected,
                )
                self.assertEqual(event.status, AuditEventStatus.FAILED)
                self.assertEqual(event.metadata_json["provider"], self.provider.name)

    def test_terminal_errors_consume_only_the_bound_state(self):
        for params, slug in (({"error": "access_denied"}, "provider_error"), ({}, "missing_params")):
            for present in ("browser-binding", "wrong", None):
                with self.subTest(slug=slug, present=present):
                    state = self.start_state(f"{slug}-{present}")
                    if present is None:
                        del self.client.cookies[OAUTH_BINDING_COOKIE]
                    else:
                        self.client.cookies[OAUTH_BINDING_COOKIE] = present
                    with patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
                        response = self.callback(state=state.state, **params)

                    self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error={slug}")
                    self.assertEqual(OAuthState.objects.filter(pk=state.pk).exists(), present != "browser-binding")
                    self.assertNotIn(OAUTH_BINDING_COOKIE, response.cookies)
                    exchange.assert_not_called()

    def test_the_link_flow_is_refused_from_another_client(self):
        user = make_user("binding_link_owner", UserRole.USER)
        auth(self.client, user)
        response = sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/")
        self.assertEqual(response.status_code, 200)
        state = redirect_state(response)
        victim = APIClient()

        response = victim.get(self.callback_url(), {"code": "c", "state": state})

        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=invalid_state")
        self.assertFalse(SocialAccount.objects.exists(), "no link may be created")
        self.assertFalse(OAuthState.objects.exists())

    def test_the_link_flow_completes_in_the_initiating_browser(self):
        user = make_user("binding_link_same_browser", UserRole.USER)
        auth(self.client, user)
        state = redirect_state(sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/"))

        with self.captureOnCommitCallbacks(execute=True), fake_provider_http(
            {"access_token": "at"}, {"sub": "uid-linked", "email": user.email},
        ):
            response = self.callback(code="c", state=state)

        self.assertEqual(mail.outbox[0].to, [user.email])
        self.assertEqual(response.url, f"{FRONTEND}/account?oauth_linked=true")
        self.assertEqual(SocialAccount.objects.get(uid="uid-linked").user, user)


class CallbackGuardTests(OAuthTestCase):
    def test_proxy_refusal_logs_a_safe_reason_and_keeps_the_failure_redirect(self):
        self.start_state()
        with (
            mock_http(dns=[PUBLIC_DNS], proxies={"https": "http://user:private-value@proxy.example"}),
            self.assertLogs("accounts.views_oauth", level="ERROR") as logs,
        ):
            response = self.callback(code="c", state="state-token")
        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")
        record, = logs.records
        line = SafeFormatter("json").format(record)
        self.assertEqual(json.loads(line)["error"], {"code": "proxy_required"})
        self.assertNotIn("private-value", line)
        self.assertNotIn("proxy.example", line)

    def test_invalid_access_tokens_are_refused_before_userinfo(self):
        for data in ({}, *({"access_token": value} for value in (None, [], {}, 123, True, "", "   "))):
            self.start_state()
            with (
                self.subTest(data=data),
                fake_provider_http(data),
                patch("accounts.views_oauth._fetch_user_info") as fetch,
            ):
                response = self.callback(code="c", state="state-token")
            self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")
            fetch.assert_not_called()
        self.assertFalse(User.objects.exists())

    def test_malformed_profile_fields_are_controlled_errors(self):
        invalid = [
            {"sub": value} for value in ([], {}, 123, True, "x" * 501, "   ")
        ] + [
            {"sub": None, "id": value} for value in ([], {}, True, 1.5, "x" * 501)
        ] + [
            {"email": value} for value in ([], {}, 123, True, "invalid", "x" * 255)
        ] + [
            {claim: value} for claim in ("given_name", "family_name")
            for value in ([], {}, 123, "x" * 151)
        ]
        for fields in invalid:
            self.start_state()
            info = {"sub": "uid", "email": "person@example.com", "email_verified": True, **fields}
            with self.subTest(fields=fields), fake_provider_http({"access_token": "at"}, info):
                response = self.callback(code="c", state="state-token")
            self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")
            self.assertFalse(User.objects.exists())
            self.assertFalse(SocialAccount.objects.exists())

    def test_profile_limits_and_numeric_ids_are_accepted(self):
        email = "a" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 61
        profiles = (
            {"sub": "u" * 500, "email": email, "given_name": "f" * 150, "family_name": "l" * 150},
            {"id": 123, "email": "numeric@example.com", "given_name": None, "family_name": None},
        )
        for info in profiles:
            self.start_state()
            with self.subTest(profile=info), fake_provider_http({"access_token": "at"}, {**info, "email_verified": True}):
                response = self.callback(code="c", state="state-token")
            self.assertTrue(response.url.startswith(f"{FRONTEND}/oauth/callback?code="))
            account = SocialAccount.objects.get(uid=str(info.get("sub") or info["id"]))
            self.assertEqual(account.user.first_name, info["given_name"] or "")
            self.assertEqual(account.user.last_name, info["family_name"] or "")

    def test_non_object_token_and_userinfo_responses_are_controlled_errors(self):
        for payloads, stage in (
            (([],), "oauth_token_request"),
            (({"access_token": "t"}, []), "oauth_userinfo"),
        ):
            self.start_state()
            with self.subTest(payloads=payloads), fake_provider_http(*payloads), self.assertLogs(
                "accounts.views_oauth", level="ERROR",
            ) as logs:
                response = self.callback(code="c", state="state-token")
            self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")
            self.assertEqual(json.loads(SafeFormatter("json").format(logs.records[0]))["error"]["code"], stage)
        self.assertFalse(SocialAccount.objects.exists())

    def test_provider_error_never_reaches_the_redirect_target(self):
        """CWE-601: the provider's error value is attacker-influenced, so a
        fixed slug is used instead of echoing it."""
        resp = self.callback(error="evil&next=https://attacker.example")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=provider_error")

    def test_missing_params_redirect(self):
        self.assertEqual(self.callback().url, f"{FRONTEND}/login?oauth_error=missing_params")

    def test_unknown_state_is_rejected(self):
        self.assertEqual(
            self.callback(code="c", state="never-issued").url,
            f"{FRONTEND}/login?oauth_error=invalid_state",
        )

    def test_state_from_a_different_provider_is_rejected(self):
        other = make_provider("other-idp")
        state = self.start_state("cross")

        with patch("accounts.views_oauth._exchange_code_for_tokens") as exchange:
            wrong = self.client.get(f"/api/v1/auth/oauth/callback/{other.name}/", {"code": "c", "state": state.state})
        self.assertEqual(wrong.url, f"{FRONTEND}/login?oauth_error=invalid_state")
        exchange.assert_not_called()
        self.assertTrue(OAuthState.objects.filter(pk=state.pk).exists())
        with fake_provider_http({"access_token": "at"}, {
            "sub": "cross", "email": "cross@example.com", "email_verified": True,
        }):
            correct = self.callback(code="c", state=state.state)
        self.assertTrue(correct.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertEqual(SocialAccount.objects.get().provider, self.provider)

    def test_expired_state_is_rejected_and_consumed(self):
        state = self.start_state("stale")
        OAuthState.objects.filter(pk=state.pk).update(
            created_at=timezone.now() - timedelta(minutes=11))

        resp = self.callback(code="c", state="stale")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=state_expired")
        self.assertFalse(OAuthState.objects.filter(pk=state.pk).exists())
        self.assertNotIn(OAUTH_BINDING_COOKIE, resp.cookies)

    def test_state_is_single_use(self):
        self.start_state("once")
        with fake_provider_http({"access_token": "at"}, {"sub": "uid-1", "email": "a@example.com", "email_verified": True}):
            first = self.callback(code="c", state="once")
        self.assertIn("/oauth/callback?code=", first.url)

        replayed = self.callback(code="c", state="once")

        self.assertEqual(replayed.url, f"{FRONTEND}/login?oauth_error=invalid_state")

    def test_provider_http_failure_is_not_leaked_to_the_browser(self):
        self.start_state("boom")

        with (
            patch("config.net.socket.getaddrinfo", return_value=PUBLIC_DNS),
            patch("urllib.request.OpenerDirector.open", side_effect=OSError("connection refused to https://idp.example/token")) as transport,
        ):
            resp = self.callback(code="c", state="boom")
            transport.assert_called_once()

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=token_exchange_failed")

    def test_profile_without_a_subject_is_rejected(self):
        self.start_state("nosub")
        with fake_provider_http({"access_token": "at"}, {"email": "a@example.com"}):
            resp = self.callback(code="c", state="nosub")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=missing_uid")

    def test_profile_without_an_email_is_rejected_for_a_new_identity(self):
        self.start_state("noemail")
        with fake_provider_http({"access_token": "at"}, {"sub": "uid-x"}):
            resp = self.callback(code="c", state="noemail")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=no_email")


class CallbackLoginTests(OAuthTestCase):
    def test_a_new_identity_is_auto_provisioned_as_a_participant(self):
        self.start_state("new")

        with fake_provider_http(
            {"access_token": "at"},
            {"sub": "uid-new", "email": "Fresh@Example.com", "email_verified": True, "given_name": "Fre", "family_name": "Sh"},
        ):
            resp = self.callback(code="c", state="new")

        user = User.objects.get(email="fresh@example.com")
        self.assertEqual(user.role, UserRole.USER, "auto-provisioned users get the lowest role")
        self.assertEqual(user.first_name, "Fre")
        self.assertFalse(user.has_usable_password())
        self.assertTrue(resp.url.startswith(f"{FRONTEND}/oauth/callback?code="))

    def test_a_known_identity_reuses_its_linked_user(self):
        existing = make_user("known", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-known", user=existing)
        self.start_state("known-state")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-known", "email": "other@example.com"}):
            self.callback(code="c", state="known-state")

        self.assertEqual(OAuthExchangeCode.objects.get().user, existing)
        self.assertEqual(User.objects.filter(email="other@example.com").count(), 0,
                         "the uid match wins; no second account is created")

    def test_a_known_identity_can_log_in_without_email(self):
        user = make_user("known_no_email", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-known", user=user)
        self.start_state()
        with fake_provider_http({"access_token": "at"}, {"sub": "uid-known"}):
            response = self.callback(code="c", state="state-token")
        self.assertTrue(response.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertEqual(OAuthExchangeCode.objects.get().user, user)

    def test_an_inactive_user_cannot_log_in(self):
        user = make_user("dormant", UserRole.USER)
        User.objects.filter(pk=user.pk).update(is_active=False)
        SocialAccount.objects.create(provider=self.provider, uid="uid-dormant", user=user)
        self.start_state("dormant-state")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-dormant", "email": user.email}):
            resp = self.callback(code="c", state="dormant-state")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=account_inactive")
        self.assertFalse(OAuthExchangeCode.objects.exists())


class CallbackExistingAccountTests(OAuthTestCase):
    """Verified email alone must not add a new credential to an existing account."""

    def _attempt(self, state, victim, **extra_claims):
        self.start_state(state)
        with fake_provider_http(
            {"access_token": "at"},
            {"sub": f"uid-{state}", "email": victim.email, **extra_claims},
        ):
            return self.callback(code="c", state=state)

    def test_a_verified_email_requires_explicit_linking(self):
        user = make_user("verified_owner", UserRole.USER)

        resp = self._attempt("verified", user, email_verified=True)

        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(OAuthExchangeCode.objects.exists())
        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=link_required")

    def test_verified_email_does_not_persist_an_identity_during_setup_or_a_refused_login(self):
        user = make_user("pending_oauth")
        User.objects.filter(pk=user.pk).update(is_active=False)
        response = self._attempt("inactive", user, email_verified=True)
        self.assertIn("link_required", response.url)
        self.assertFalse(user.social_accounts.exists())
        User.objects.filter(pk=user.pk).update(is_active=True, must_change_password=True)
        response = self._attempt("setup", user, email_verified=True)
        self.assertIn("link_required", response.url)
        self.assertFalse(OAuthExchangeCode.objects.filter(user=user).exists())
        self.assertFalse(user.social_accounts.exists())
        User.objects.filter(pk=user.pk).update(must_change_password=False)
        self.provider.require_mfa_claim = True
        self.provider.save(update_fields=["require_mfa_claim"])
        response = self._attempt("denied", user, email_verified=True)
        self.assertIn("mfa_claim_missing", response.url)
        self.assertFalse(user.social_accounts.exists())

    def test_an_absent_email_verified_claim_is_refused(self):
        """Most of the real risk: a provider that simply omits the claim."""
        victim = make_user("victim_absent", UserRole.ADMIN)

        resp = self._attempt("absent", victim)

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=email_not_verified")
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(OAuthExchangeCode.objects.exists(), "no session may be issued")

    def test_an_explicitly_unverified_email_is_refused(self):
        victim = make_user("victim_false", UserRole.ADMIN)

        resp = self._attempt("false", victim, email_verified=False)

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=email_not_verified")
        self.assertFalse(SocialAccount.objects.exists())

    def test_a_truthy_but_non_true_claim_is_refused(self):
        """`"false"` and `0` are both truthy/falsy traps; only a real True passes."""
        victim = make_user("victim_str", UserRole.ADMIN)

        resp = self._attempt("stringy", victim, email_verified="false")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=email_not_verified")
        self.assertFalse(SocialAccount.objects.exists())

    def test_a_refusal_is_audited_against_the_targeted_account(self):
        victim = make_user("victim_audit", UserRole.ADMIN)

        self._attempt("audited", victim, email_verified=False)

        event = AuditEvent.objects.get()
        self.assertEqual(event.action_category, AuditActionCategory.AUTH)
        self.assertEqual(event.action_type, "oauth.link_refused")
        self.assertEqual(event.status, AuditEventStatus.DENIED)
        self.assertEqual(event.target_id, str(victim.pk))
        self.assertEqual(event.metadata_json["provider"], self.provider.name)

    def test_provisioning_a_brand_new_account_requires_verified_email(self):
        self.start_state("brandnew")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-brandnew", "email": "nobody@example.com"}):
            resp = self.callback(code="c", state="brandnew")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=email_not_verified")
        self.assertFalse(User.objects.filter(email="nobody@example.com").exists())
        self.assertTrue(AuditEvent.objects.filter(action_type="oauth.provision_refused").exists())

    def test_the_audited_claim_value_is_bounded(self):
        self.start_state("bounded")
        claim = {"x": "y" * 500}

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-b", "email": "b@example.com", "email_verified": claim}):
            self.callback(code="c", state="bounded")

        recorded = AuditEvent.objects.get(action_type="oauth.provision_refused").metadata_json["email_verified"]
        self.assertIsInstance(recorded, str)
        self.assertLessEqual(len(recorded), 32)

    def test_provider_can_opt_in_to_missing_email_verified_claim(self):
        self.provider.trust_missing_email_verified = True
        self.provider.save(update_fields=["trust_missing_email_verified"])
        self.start_state("trusted")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-trusted", "email": "trusted@example.com"}):
            resp = self.callback(code="c", state="trusted")

        self.assertTrue(resp.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertEqual(User.objects.get(email="trusted@example.com").role, UserRole.USER)

    def test_provisioning_rejects_unverified_and_non_boolean_claims_even_when_trusted(self):
        for trusted in (False, True):
            self.provider.trust_missing_email_verified = trusted
            self.provider.save(update_fields=["trust_missing_email_verified"])
            for claim in (False, None, "true", 1):
                with self.subTest(trusted=trusted, claim=claim):
                    self.start_state("unverified")
                    with fake_provider_http(
                        {"access_token": "at"},
                        {"sub": "uid-unverified", "email": "unverified@example.com", "email_verified": claim},
                    ):
                        resp = self.callback(code="c", state="unverified")
                    self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=email_not_verified")
                    self.assertFalse(User.objects.filter(email="unverified@example.com").exists())
                    self.assertFalse(SocialAccount.objects.filter(uid="uid-unverified").exists())

    def test_trust_exception_cannot_inherit_an_existing_account(self):
        self.provider.trust_missing_email_verified = True
        self.provider.save(update_fields=["trust_missing_email_verified"])
        victim = make_user("trusted_victim", UserRole.ADMIN)
        resp = self._attempt("trusted-existing", victim)
        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=email_not_verified")
        self.assertFalse(SocialAccount.objects.filter(user=victim).exists())

    def test_a_previously_linked_identity_is_unaffected(self):
        """Once the link exists, the uid match short-circuits before any email
        handling — so an established login does not start failing."""
        user = make_user("already_linked", UserRole.ADMIN)
        SocialAccount.objects.create(provider=self.provider, uid="uid-established", user=user)
        self.start_state("established")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-established", "email": user.email}):
            resp = self.callback(code="c", state="established")

        self.assertTrue(resp.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertEqual(OAuthExchangeCode.objects.get().user, user)

    def test_email_matching_is_case_insensitive(self):
        user = make_user("case_user", UserRole.USER)
        self.start_state("case")

        with fake_provider_http(
            {"access_token": "at"},
            {"sub": "uid-case", "email": user.email.upper(), "email_verified": True},
        ):
            self.callback(code="c", state="case")

        self.assertFalse(SocialAccount.objects.exists())
        self.assertEqual(User.objects.filter(email__iexact=user.email).count(), 1)


class CallbackLinkFlowTests(OAuthTestCase):
    def _assert_revoked_link_refused(self, *, during_provider_io):
        from .jwt_utils import make_jwt_for_user
        from .session_revocation import revoke_sessions

        for participant_origin, existing in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(participant_origin=participant_origin, existing=existing):
                user = make_user(f"revoked_link_{participant_origin}_{existing}")
                tokens = make_jwt_for_user(user, participant_link=participant_origin)
                self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
                initiation = sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/")
                self.assertEqual(initiation.status_code, 200)
                state = OAuthState.objects.get(user=user)
                self.assertEqual(state.session_version, user.session_version)
                uid = user.username
                if existing:
                    SocialAccount.objects.create(
                        provider=self.provider, uid=uid, user=user, from_participant_link=True,
                    )
                if not during_provider_io:
                    revoke_sessions(user)

                def profile(*args):
                    if during_provider_io:
                        revoke_sessions(user)
                    return {"sub": uid, "email": user.email, "email_verified": True}

                with patch("accounts.views_oauth._exchange_code_for_tokens", return_value={"access_token": "at"}), patch(
                    "accounts.views_oauth._fetch_user_info", side_effect=profile,
                ):
                    response = self.callback(code="c", state=redirect_state(initiation))
                self.assertEqual(response.url, f"{FRONTEND}/account?oauth_error=session_revoked")
                self.assertEqual(SocialAccount.objects.filter(user=user).count(), int(existing))
                if existing:
                    self.assertTrue(SocialAccount.objects.get(user=user).from_participant_link)
                self.assertFalse(OAuthState.objects.filter(pk=state.pk).exists())
                self.assertTrue(AuditEvent.objects.filter(
                    action_type="oauth.link_refused", target_id=str(user.pk),
                    metadata_json__reason="session_revoked",
                ).exists())

    def test_linking_refuses_revocation_before_callback(self):
        self._assert_revoked_link_refused(during_provider_io=False)

    def test_linking_refuses_revocation_during_provider_io(self):
        self._assert_revoked_link_refused(during_provider_io=True)

    def test_linking_refuses_legacy_authority_without_a_session_version(self):
        user = make_user("legacy_linking_authority")
        state = self.start_state(user=user)
        state.session_version = None
        state.save(update_fields=["session_version"])
        with fake_provider_http({"access_token": "at"}, {"sub": "legacy", "email": user.email, "email_verified": True}):
            response = self.callback(code="c", state=state.state)
        self.assertEqual(response.url, f"{FRONTEND}/account?oauth_error=session_revoked")
        self.assertFalse(SocialAccount.objects.exists())

    def test_deleted_link_owner_is_not_reinterpreted_as_login(self):
        user = make_user("deleted_before_callback")
        state = self.start_state(user=user)
        email = user.email
        user.delete()
        with fake_provider_http({"access_token": "at"}, {"sub": "deleted", "email": email, "email_verified": True}):
            response = self.callback(code="c", state=state.state)
        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=account_inactive")
        self.assertFalse(User.objects.filter(email=email).exists())
        self.assertFalse(SocialAccount.objects.exists())

    def test_linking_rechecks_ownership_after_a_competing_insert(self):
        claimer, owner = make_user("racing_claimer"), make_user("racing_owner")
        state = self.start_state(user=claimer)
        original = SocialAccount.objects.get_or_create

        def competing_insert(**kwargs):
            SocialAccount.objects.create(
                provider=self.provider, uid="racing-identity", user=owner, from_participant_link=True,
            )
            return original(**kwargs)

        with fake_provider_http({"access_token": "at"}, {"sub": "racing-identity", "email": claimer.email}), patch(
            "accounts.views_oauth.SocialAccount.objects.get_or_create", side_effect=competing_insert,
        ):
            response = self.callback(code="c", state=state.state)
        self.assertEqual(response.url, f"{FRONTEND}/account?oauth_error=already_linked_other")
        social = SocialAccount.objects.get(uid="racing-identity")
        self.assertEqual(social.user_id, owner.pk)
        self.assertTrue(social.from_participant_link)
        self.assertFalse(AuditEvent.objects.filter(action_type="oauth.link").exists())

    def test_legacy_login_reports_an_identity_removed_while_waiting_for_the_lock(self):
        user = make_user("removed_legacy_identity")
        social = SocialAccount.objects.create(
            provider=self.provider, user=user, uid="removed-identity", from_participant_link=True,
        )
        state = self.start_state()
        lock = User.objects.locked

        def remove_before_lock():
            SocialAccount.objects.filter(pk=social.pk).delete()
            return lock()

        with fake_provider_http(
            {"access_token": "at"}, {"sub": social.uid, "email": user.email, "email_verified": True},
        ), patch("accounts.views_oauth.User.objects.locked", side_effect=remove_before_lock):
            response = self.callback(code="c", state=state.state)
        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=identity_removed")
        self.assertEqual(AuditEvent.objects.get(action_type="oauth.login_failed").metadata_json["reason"], "identity_removed")
        self.assertFalse(OAuthExchangeCode.objects.exists())

    def test_participant_link_initiation_records_its_origin(self):
        from .jwt_utils import make_jwt_for_user

        user = make_user("participant_linker", UserRole.USER)
        tokens = make_jwt_for_user(user, participant_link=True)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        response = sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(OAuthState.objects.get().from_participant_link)

    def test_participant_linking_rechecks_current_email_after_provider_io(self):
        user = make_user("oauth_email_race")
        for existing in (False, True):
            with self.subTest(existing=existing):
                user.email = "old@example.com"
                user.save(update_fields=["email"])
                state = self.start_state("email-race", user=user)
                state.from_participant_link = True
                state.save(update_fields=["from_participant_link"])
                if existing:
                    SocialAccount.objects.create(
                        provider=self.provider, user=user, uid="race-identity", from_participant_link=True,
                    )

                def profile(*args):
                    User.objects.filter(pk=user.pk).update(email="current@example.com")
                    return {"sub": "race-identity", "email": "old@example.com", "email_verified": True}

                with patch("accounts.views_oauth._exchange_code_for_tokens", return_value={"access_token": "at"}), patch(
                    "accounts.views_oauth._fetch_user_info", side_effect=profile,
                ):
                    response = self.callback(code="c", state="email-race")
                self.assertEqual(response.url, f"{FRONTEND}/account?oauth_error=email_not_verified")
                self.assertEqual(SocialAccount.objects.filter(user=user).count(), int(existing))
                if existing:
                    self.assertTrue(SocialAccount.objects.get(user=user).from_participant_link)

    def test_linking_refuses_account_deleted_during_provider_io(self):
        user = make_user("oauth_deleted_linker")
        state = self.start_state("deleted-linker", user=user)

        def profile(*args):
            user.delete()
            return {"sub": "deleted-identity", "email": "old@example.com", "email_verified": True}

        with patch("accounts.views_oauth._exchange_code_for_tokens", return_value={"access_token": "at"}), patch(
            "accounts.views_oauth._fetch_user_info", side_effect=profile,
        ):
            response = self.callback(code="c", state=state.state)
        self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=account_inactive")
        self.assertFalse(SocialAccount.objects.filter(uid="deleted-identity").exists())

    def test_api_key_cannot_initiate_oauth_linking(self):
        from .api_keys import generate_key
        from .models import ApiKey

        user = make_user("oauth_api_key")
        raw, prefix, hashed = generate_key()
        ApiKey.objects.create(user=user, name="OAuth refusal", prefix=prefix, hashed_key=hashed)
        self.client.credentials(HTTP_AUTHORIZATION=f"Api-Key {raw}")
        response = sensitive(self.client, f"/api/v1/auth/oauth/link/{self.provider.name}/")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(OAuthState.objects.exists())

    def test_participant_linking_requires_the_providers_verified_account_email(self):
        user = make_user("participant_link_owner", UserRole.USER)
        for email, verified, expected in (
            ("operator@example.com", True, False),
            (user.email, False, False),
            (user.email.upper(), True, True),
            (f" {user.email.upper()} ", True, True),
        ):
            with self.subTest(email=email, verified=verified):
                state = self.start_state("participant-link", user=user)
                state.from_participant_link = True
                state.save(update_fields=["from_participant_link"])
                with fake_provider_http({"access_token": "at"}, {
                    "sub": "participant-identity", "email": email, "email_verified": verified,
                }):
                    response = self.callback(code="c", state=state.state)
                self.assertEqual(SocialAccount.objects.filter(user=user).exists(), expected)
                if expected:
                    self.assertFalse(SocialAccount.objects.get(user=user).from_participant_link)
                else:
                    self.assertEqual(response.url, f"{FRONTEND}/account?oauth_error=email_not_verified")

    def test_unproven_legacy_social_identity_requires_verified_account_email_on_login(self):
        user = make_user("legacy_participant_social", UserRole.USER, password=None)
        social = SocialAccount.objects.create(
            provider=self.provider, uid="legacy-identity", user=user, from_participant_link=True,
        )
        for email, expected in (("operator@example.com", False), (user.email, True)):
            with self.subTest(email=email):
                self.start_state("legacy-login")
                with fake_provider_http({"access_token": "at"}, {
                    "sub": social.uid, "email": email, "email_verified": True,
                }):
                    callback = self.callback(code="c", state="legacy-login")
                self.assertEqual(OAuthExchangeCode.objects.filter(user=user).exists(), expected)
                social.refresh_from_db()
                self.assertEqual(social.from_participant_link, not expected)
        self.assertEqual(social.extra_data, {"email": user.email, "email_verified": True})
        code = parse_qs(urlsplit(callback.url).query)["code"][0]
        exchange = self.client.post("/api/v1/auth/oauth/token-exchange/", {"code": code}, format="json")
        self.assertEqual(exchange.status_code, 200)
        initial = self.client.post("/api/v1/auth/me/set-initial-password/", {"new_password": "New-Password42!"})
        self.assertEqual(initial.data["params"]["methods"], ["email"])
        self.assertEqual(self.client.post("/api/v1/auth/me/api-keys/", {"name": "No"}).status_code, 403)

    def test_policy_trusted_omission_does_not_become_a_verified_claim(self):
        self.provider.trust_missing_email_verified = True
        self.provider.save()
        user = make_user("trusted_identity", password=None)
        identity = SocialAccount.objects.create(provider=self.provider, uid="trusted", user=user)
        self.start_state("trusted-login")
        with fake_provider_http({"access_token": "at"}, {"sub": identity.uid, "email": user.email}):
            self.callback(code="c", state="trusted-login")
        identity.refresh_from_db()
        self.assertEqual(identity.extra_data, {"email": user.email})
        auth(self.client, user)
        path = "/api/v1/auth/me/set-initial-password/"
        data = {"new_password": "New-Password42!"}
        self.assertEqual(self.client.post(path, data).data["params"]["methods"], ["email"])
        self.provider.trust_missing_email_verified = False
        self.provider.save()
        self.assertEqual(self.client.post(path, data).data["code"], "reauth_unavailable")

    def test_established_passwordless_identity_can_recover_missing_mailbox_evidence(self):
        user = make_user("old_identity", password=None)
        social = SocialAccount.objects.create(provider=self.provider, uid="established", user=user)
        for email, verified in (("different@example.com", False), (user.email, True)):
            with self.subTest(email=email):
                self.start_state("known-login")
                with fake_provider_http({"access_token": "at"}, {
                    "sub": social.uid, "email": email, "email_verified": True, "given_name": "Unneeded",
                }):
                    callback = self.callback(code="c", state="known-login")
                code = parse_qs(urlsplit(callback.url).query)["code"][0]
                exchange = self.client.post("/api/v1/auth/oauth/token-exchange/", {"code": code}, format="json")
                self.assertEqual(exchange.status_code, 200)
                social.refresh_from_db()
                self.assertEqual(social.extra_data, {"email": user.email, "email_verified": True} if verified else {})
                initial = self.client.post("/api/v1/auth/me/set-initial-password/", {"new_password": "New-Password42!"})
                self.assertEqual(initial.data["code"], "reauth_required" if verified else "reauth_unavailable")
                if verified:
                    self.assertEqual(initial.data["params"]["methods"], ["email"])
                self.assertEqual(self.client.post("/api/v1/auth/me/api-keys/", {"name": "No"}).status_code, 403)

    def test_single_session_revocation_during_provider_io_ends_linking(self):
        user = make_user("retired_link")
        state = self.start_state("link", user=user)

        def finish(*args):
            user.browser_sessions.filter(pk=state.login_id).delete()
            return {"sub": "retired", "email": user.email}

        with fake_provider_http({"access_token": "at"}), patch("accounts.views_oauth._fetch_user_info", finish):
            response = self.callback(code="c", state="link")
        self.assertIn("oauth_error=session_revoked", response.url)
        self.assertFalse(SocialAccount.objects.filter(user=user).exists())

    def test_linking_attaches_the_identity_to_the_state_owner(self):
        user = make_user("owner_link", UserRole.USER)
        self.start_state("link", user=user)

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-link", "email": "anything@example.com"}):
            resp = self.callback(code="c", state="link")

        self.assertEqual(resp.url, f"{FRONTEND}/account?oauth_linked=true")
        self.assertEqual(SocialAccount.objects.get(uid="uid-link").user, user)
        self.assertFalse(OAuthExchangeCode.objects.exists(), "linking must not mint a session")

    def test_an_identity_already_linked_elsewhere_is_refused(self):
        holder = make_user("holder", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-taken", user=holder)
        other = make_user("other_link", UserRole.USER)
        self.start_state("link-taken", user=other)

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-taken", "email": "x@example.com"}):
            resp = self.callback(code="c", state="link-taken")

        self.assertEqual(resp.url, f"{FRONTEND}/account?oauth_error=already_linked_other")
        self.assertEqual(SocialAccount.objects.get(uid="uid-taken").user, holder)

    def test_relinking_the_same_identity_to_the_same_user_is_idempotent(self):
        user = make_user("relink", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-same", user=user)
        self.start_state("relink-state", user=user)

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-same", "email": user.email}):
            resp = self.callback(code="c", state="relink-state")

        self.assertEqual(resp.url, f"{FRONTEND}/account?oauth_linked=true")
        self.assertEqual(SocialAccount.objects.filter(uid="uid-same").count(), 1)


class SocialAccountTests(OAuthTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user("sa_user", UserRole.USER)
        self.other = make_user("sa_other", UserRole.USER)
        self.mine = SocialAccount.objects.create(provider=self.provider, uid="mine", user=self.user)
        self.theirs = SocialAccount.objects.create(provider=self.provider, uid="theirs", user=self.other)

    def test_listing_shows_only_the_callers_own_accounts(self):
        auth(self.client, self.user)

        resp = self.client.get(SOCIAL_ACCOUNTS)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual([a["id"] for a in resp.data], [self.mine.pk])

    def test_a_caller_can_unlink_their_own_account(self):
        auth(self.client, self.user)

        with self.captureOnCommitCallbacks(execute=True):
            resp = sensitive(self.client, f"{SOCIAL_ACCOUNTS}{self.mine.pk}/", method="delete")

        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(SocialAccount.objects.filter(pk=self.mine.pk).exists())

    def test_a_caller_cannot_unlink_somebody_elses(self):
        auth(self.client, self.user)

        resp = self.client.delete(f"{SOCIAL_ACCOUNTS}{self.theirs.pk}/")

        self.assertEqual(resp.status_code, 404)
        self.assertTrue(SocialAccount.objects.filter(pk=self.theirs.pk).exists())

    def test_anonymous_callers_are_refused(self):
        self.client.credentials()

        self.assertEqual(self.client.get(SOCIAL_ACCOUNTS).status_code, 401)


class ProviderConfigAuditTests(OAuthTestCase):
    """Provider configuration is the highest-leverage thing an admin can change
    here: repointing token_url or userinfo_url redirects authentication itself.
    It is audited under GOVERNANCE, like the other admin-only config endpoints.
    """

    def setUp(self):
        super().setUp()
        auth(self.client, make_user("prov_admin", UserRole.ADMIN))

    def _payload(self, **overrides):
        payload = {
            "name": "newidp",
            "display_name": "New IdP",
            "client_id": "new-client",
            "client_secret": "new-secret",
            "authorization_url": "https://new.example/authorize",
            "token_url": "https://new.example/token",
            "userinfo_url": "https://new.example/userinfo",
            "redirect_url": "https://app.example/callback",
            "scope": "openid email",
            "enabled": True,
        }
        payload.update(overrides)
        return payload

    def test_creating_a_provider_is_audited(self):
        resp = sensitive(self.client, PROVIDERS_CONFIG, self._payload())

        self.assertEqual(resp.status_code, 201)
        event = AuditEvent.objects.get(action_type="oauth_provider.create")
        self.assertEqual(event.action_category, AuditActionCategory.GOVERNANCE)
        self.assertEqual(event.target_display, "newidp")
        self.assertEqual(event.changes_json["token_url"]["after"], "https://new.example/token")

    def test_a_created_providers_secret_is_never_stored_in_the_event(self):
        sensitive(self.client, PROVIDERS_CONFIG, self._payload())

        event = AuditEvent.objects.get(action_type="oauth_provider.create")
        self.assertNotIn("new-secret", json.dumps(event.changes_json))
        self.assertNotIn("new-secret", json.dumps(event.metadata_json))

    def test_token_url_rejects_a_configured_verifier_on_create_and_update(self):
        token_url = "https://idp.example/token?tenant=one&code%5Fverifier=static-value"
        for response in (
            self.client.post(PROVIDERS_CONFIG, self._payload(token_url=token_url), format="json"),
            self.client.patch(
                f"{PROVIDERS_CONFIG}{self.provider.pk}/", {"token_url": token_url.replace("code", "Code")}, format="json",
            ),
        ):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data["code"], "oauth_static_verifier")
            self.assertEqual(response.data["token_url"], [response.data["detail"]])
            self.assertIn("code_verifier", response.data["detail"])
            self.assertNotIn("static-value", str(response.data).lower())
        self.assertFalse(AuditEvent.objects.filter(action_type__startswith="oauth_provider.").exists())
        self.assertEqual(OAuthProvider.objects.get().token_url, self.provider.token_url)

    def test_removing_a_legacy_verifier_keeps_its_value_out_of_the_audit_diff(self):
        clean = self.provider.token_url
        # A migrated provider's secret is bound to the full legacy URL.
        secret = self.provider.client_secret
        self.provider.token_url = f"{clean}?tenant=one&code%5Fverifier=static-value"
        self.provider.client_secret = secret
        self.provider.save(update_fields=["token_url", "client_secret_encrypted"])
        response = sensitive(
            self.client, f"{PROVIDERS_CONFIG}{self.provider.pk}/", {"token_url": clean}, method="patch",
        )
        self.assertEqual(response.status_code, 200)
        event = AuditEvent.objects.get(action_type="oauth_provider.update")
        self.assertEqual(response.data["redirect_url"], self.provider.redirect_url)
        self.assertEqual(event.changes_json, {"token_url": {"before": f"{clean}?[redacted]", "after": clean}})
        self.assertNotIn("static-value", str(event.metadata_json))
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.client_secret, secret)

    def test_redacted_query_edit_identifies_only_the_changed_field(self):
        url = self.provider.authorization_url
        first = f"{url}?tenant=one&Code%5FVerifier=static-value"
        self.provider.authorization_url = first
        self.provider.userinfo_url += "?code_verifier=other-value"
        self.provider.save()
        response = sensitive(
            self.client, f"{PROVIDERS_CONFIG}{self.provider.pk}/",
            {"authorization_url": first.replace("tenant=one", "tenant=two")}, method="patch",
        )
        self.assertEqual(response.status_code, 200)
        event = AuditEvent.objects.get(action_type="oauth_provider.update")
        masked = f"{url}?[redacted]"
        self.assertEqual(event.changes_json, {"authorization_url": {"before": masked, "after": masked}})

    def test_repointing_the_token_url_shows_before_and_after(self):
        url = f"{PROVIDERS_CONFIG}{self.provider.pk}/"

        resp = sensitive(self.client, url, {"token_url": "https://attacker.example/token"}, method="patch")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["redirect_url"], self.provider.redirect_url)
        event = AuditEvent.objects.get(action_type="oauth_provider.update")
        self.assertEqual(
            event.changes_json["token_url"],
            {"before": "https://idp.example/token", "after": "https://attacker.example/token"},
        )

    def test_trusted_missing_claim_policy_is_admin_only_and_audited(self):
        url = f"{PROVIDERS_CONFIG}{self.provider.pk}/"
        auth(self.client, make_user("trust_non_admin", UserRole.USER))
        denied = sensitive(self.client, url, {"trust_missing_email_verified": True}, method="patch")
        self.assertEqual(denied.status_code, 403)
        self.provider.refresh_from_db()
        self.assertFalse(self.provider.trust_missing_email_verified)

        auth(self.client, make_user("trust_admin", UserRole.ADMIN))
        response = sensitive(self.client, url, {"trust_missing_email_verified": True}, method="patch")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["trust_missing_email_verified"])
        event = AuditEvent.objects.get(action_type="oauth_provider.update")
        self.assertEqual(event.changes_json["trust_missing_email_verified"], {"before": False, "after": True})

    def test_a_secret_rotation_is_recorded_as_a_flag_not_a_value(self):
        """The secret must not reach the audit trail, but rotating it is
        exactly the kind of change worth being able to see after the fact."""
        url = f"{PROVIDERS_CONFIG}{self.provider.pk}/"

        sensitive(self.client, url, {"client_secret": "rotated-secret"}, method="patch")

        event = AuditEvent.objects.get(action_type="oauth_provider.update")
        self.assertTrue(event.metadata_json["client_secret_rotated"])
        self.assertNotIn("rotated-secret", json.dumps(event.metadata_json))
        self.assertNotIn("rotated-secret", json.dumps(event.changes_json))

    def test_an_unrelated_edit_does_not_claim_the_secret_rotated(self):
        url = f"{PROVIDERS_CONFIG}{self.provider.pk}/"

        sensitive(self.client, url, {"scope": "openid"}, method="patch")

        self.assertFalse(AuditEvent.objects.get(action_type="oauth_provider.update")
                         .metadata_json["client_secret_rotated"])

    def test_deleting_a_provider_records_how_many_links_it_took_with_it(self):
        user = make_user("linked_to_doomed", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="doomed", user=user)

        resp = sensitive(self.client, f"{PROVIDERS_CONFIG}{self.provider.pk}/", method="delete")

        self.assertEqual(resp.status_code, 204)
        event = AuditEvent.objects.get(action_type="oauth_provider.delete")
        self.assertEqual(event.action_category, AuditActionCategory.GOVERNANCE)
        self.assertEqual(event.target_display, "testidp")
        self.assertEqual(event.metadata_json["unlinked_social_accounts"], 1)


class OAuthFlowAuditTests(OAuthTestCase):
    def _event(self, action_type):
        return AuditEvent.objects.get(action_type=action_type)

    def test_a_successful_login_is_audited(self):
        user = make_user("audit_login", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-login", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-login", "email": user.email}):
            callback = self.callback(code="c", state="s")

        event = self._event("oauth.login")
        self.assertEqual(event.action_category, AuditActionCategory.AUTH)
        self.assertEqual(event.status, AuditEventStatus.SUCCESS)
        self.assertEqual(event.target_id, str(user.pk))
        self.assertEqual(event.metadata_json["provider"], "testidp")
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.login").exists())

        code = parse_qs(urlsplit(callback.url).query)["code"][0]
        self.assertEqual(OAuthExchangeCode.objects.get(user=user).code_hash, hash_secret(code))
        response = self.client.post("/api/v1/auth/oauth/token-exchange/", {"code": code}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("openzev_access", response.cookies)
        self.assertIn("openzev_refresh", response.cookies)
        self.assertEqual(self.client.post("/api/v1/auth/oauth/token-exchange/", {"code": code}, format="json").status_code, 400)
        session = self._event("auth.login")
        self.assertEqual(session.actor_user_id, user.pk)
        self.assertEqual(session.target_id, str(user.pk))
        self.assertEqual(session.metadata_json["method"], "oauth")

    def test_provisioning_a_new_account_is_audited_separately_from_the_login(self):
        """Account creation deserves its own event — it is the moment a new
        principal appears, not just a session."""
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-p", "email": "brand@example.com", "email_verified": True}):
            self.callback(code="c", state="s")

        provision = self._event("oauth.provision")
        self.assertEqual(provision.metadata_json["role"], UserRole.USER)
        self.assertEqual(provision.target_display, "brand@example.com")
        self.assertTrue(AuditEvent.objects.filter(action_type="oauth.login").exists())

    def test_existing_account_match_is_audited_as_refused(self):
        user = make_user("audit_claim", UserRole.USER)
        self.start_state("s")

        with fake_provider_http(
            {"access_token": "at"},
            {"sub": "uid-claim", "email": user.email, "email_verified": True},
        ):
            self.callback(code="c", state="s")

        self.assertEqual(self._event("oauth.link_refused").metadata_json["reason"], "link_required")

    def test_an_invalid_state_is_audited_as_a_failure(self):
        """The clearest CSRF/replay signal the flow produces."""
        for state in ("forged", "for\x00ged"):
            with self.subTest(state=state):
                AuditEvent.objects.all().delete()
                self.callback(code="c", state=state)

                event = self._event("oauth.login_failed")
                self.assertEqual(event.status, AuditEventStatus.FAILED)
                self.assertEqual(event.metadata_json["reason"], "invalid_state")

    def test_a_null_byte_in_the_provider_slug_is_not_found(self):
        self.assertEqual(self.client.get("/api/v1/auth/oauth/callback/a%00b/?code=c&state=s").status_code, 404)
        self.assertEqual(self.client.post("/api/v1/auth/oauth/login/a%00b/").status_code, 404)

    def test_an_inactive_account_is_audited_against_that_account(self):
        user = make_user("audit_inactive", UserRole.USER)
        User.objects.filter(pk=user.pk).update(is_active=False)
        SocialAccount.objects.create(provider=self.provider, uid="uid-inactive", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-inactive", "email": user.email}):
            self.callback(code="c", state="s")

        event = self._event("oauth.login_failed")
        self.assertEqual(event.status, AuditEventStatus.DENIED)
        self.assertEqual(event.target_id, str(user.pk))
        self.assertEqual(event.metadata_json["reason"], "account_inactive")

    def test_a_token_exchange_failure_is_audited(self):
        self.start_state("s")

        with (
            patch("config.net.socket.getaddrinfo", return_value=PUBLIC_DNS),
            patch("urllib.request.OpenerDirector.open", side_effect=OSError("boom")) as transport,
        ):
            self.callback(code="c", state="s")
            transport.assert_called_once()

        self.assertEqual(self._event("oauth.login_failed").metadata_json["reason"],
                         "token_exchange_failed")

    def test_only_a_bound_invalid_request_is_audited_without_provider_text(self):
        self.start_state()
        params = {"state": "state-token", "error": "invalid_request", "error_description": "private data"}
        self.callback(error="invalid_request", state="wrong")
        self.assertFalse(AuditEvent.objects.exists())
        self.callback(**params)
        self.callback(**params)
        event = self._event("oauth.login_failed")
        self.assertEqual(event.metadata_json["reason"], "provider_invalid_request")
        self.assertNotIn("private data", str(event.metadata_json))

    def test_normal_user_cancellation_is_not_audited(self):
        """Declining consent at the provider, and bare GETs from crawlers, are
        ordinary traffic — auditing them would bury the real signals."""
        self.callback(error="access_denied")
        self.callback()

        self.assertFalse(AuditEvent.objects.exists())

    def test_linking_and_unlinking_are_audited(self):
        user = make_user("audit_link", UserRole.USER)
        self.start_state("s", user=user)
        with fake_provider_http({"access_token": "at"}, {"sub": "uid-l", "email": user.email}):
            self.callback(code="c", state="s")
        self.assertEqual(self._event("oauth.link").target_id, str(user.pk))

        auth(self.client, user)
        account = SocialAccount.objects.get(uid="uid-l")
        sensitive(self.client, f"{SOCIAL_ACCOUNTS}{account.pk}/", method="delete")

        unlink = self._event("oauth.unlink")
        self.assertEqual(unlink.target_id, str(user.pk))
        self.assertEqual(unlink.metadata_json["provider"], "testidp")

    def test_linking_an_identity_owned_by_someone_else_is_audited_as_denied(self):
        holder = make_user("audit_holder", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-held", user=holder)
        claimer = make_user("audit_claimer", UserRole.USER)
        self.start_state("s", user=claimer)

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-held", "email": claimer.email}):
            self.callback(code="c", state="s")

        event = self._event("oauth.link_refused")
        self.assertEqual(event.status, AuditEventStatus.DENIED)
        self.assertEqual(event.target_id, str(claimer.pk))
        self.assertEqual(event.metadata_json["reason"], "already_linked_other")


class OAuthMfaClaimTests(OAuthTestCase):
    """Spec 2026-09-two-factor-authentication.md §5.4 door 4: the IdP owns
    authentication, so this is opt-in per provider — the default leaves OAuth
    completely unaffected, and only a provider explicitly configured to
    require it is checked against its own ``amr`` claim."""

    def setUp(self):
        super().setUp()
        self.provider.require_mfa_claim = True
        self.provider.save(update_fields=["require_mfa_claim"])

    def test_login_refused_without_an_mfa_amr_value(self):
        user = make_user("oauth_mfa_pwd_only", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-noamr", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-noamr", "email": user.email, "amr": ["pwd"]}):
            resp = self.callback(code="c", state="s")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=mfa_claim_missing")
        event = AuditEvent.objects.get(action_type="oauth.login_failed")
        self.assertEqual(event.status, AuditEventStatus.DENIED)
        self.assertEqual(event.metadata_json["reason"], "mfa_claim_missing")
        self.assertEqual(event.target_id, str(user.pk))
        self.assertFalse(OAuthExchangeCode.objects.exists())

    def test_missing_amr_claim_entirely_is_refused(self):
        user = make_user("oauth_mfa_no_claim", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-none", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-none", "email": user.email}):
            resp = self.callback(code="c", state="s")

        self.assertEqual(resp.url, f"{FRONTEND}/login?oauth_error=mfa_claim_missing")

    def test_login_succeeds_with_an_mfa_amr_value(self):
        user = make_user("oauth_mfa_satisfied", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-amr", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-amr", "email": user.email, "amr": ["mfa", "pwd"]}):
            resp = self.callback(code="c", state="s")

        self.assertTrue(resp.url.startswith(f"{FRONTEND}/oauth/callback?code="))
        self.assertTrue(OAuthExchangeCode.objects.filter(user=user).exists())

    def test_amr_as_a_space_separated_string_is_also_accepted(self):
        """Some providers send a space-separated string rather than a JSON
        array — tolerate the OIDC-spirit-compliant shape, not just the
        textbook one."""
        user = make_user("oauth_mfa_string_amr", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-str", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-str", "email": user.email, "amr": "pwd otp"}):
            resp = self.callback(code="c", state="s")

        self.assertTrue(resp.url.startswith(f"{FRONTEND}/oauth/callback?code="))

    def test_provider_without_the_requirement_is_unaffected(self):
        """The default (require_mfa_claim=False) is today's behaviour,
        unchanged, regardless of what amr says or doesn't say."""
        self.provider.require_mfa_claim = False
        self.provider.save(update_fields=["require_mfa_claim"])
        user = make_user("oauth_mfa_default", UserRole.USER)
        SocialAccount.objects.create(provider=self.provider, uid="uid-default", user=user)
        self.start_state("s")

        with fake_provider_http({"access_token": "at"}, {"sub": "uid-default", "email": user.email}):
            resp = self.callback(code="c", state="s")

        self.assertTrue(resp.url.startswith(f"{FRONTEND}/oauth/callback?code="))


class ProviderUrlSerializerTests(TestCase):
    @override_settings(DEBUG=False)
    def test_a_stored_plain_http_endpoint_can_be_resubmitted_but_not_newly_set(self):
        from .serializers import OAuthProviderSerializer

        provider = OAuthProvider.objects.create(
            name="legacy", client_id="c", client_secret="s",
            authorization_url="http://idp.example/auth", token_url="http://idp.example/token",
            userinfo_url="http://idp.example/userinfo", redirect_url="https://app.example/cb",
        )
        unchanged = OAuthProviderSerializer(provider, data={"token_url": "http://idp.example/token", "enabled": False}, partial=True)
        self.assertTrue(unchanged.is_valid(), unchanged.errors)
        changed = OAuthProviderSerializer(provider, data={"token_url": "http://idp.example/other"}, partial=True)
        self.assertFalse(changed.is_valid())
        self.assertIn("token_url", changed.errors)


class OAuthCallbackRevocationTests(OAuthTestCase):
    def test_callback_does_not_issue_a_code_after_revocation_or_deactivation(self):
        for change in ("version", "inactive"):
            with self.subTest(change=change):
                user = make_user(f"callback_{change}")
                SocialAccount.objects.create(provider=self.provider, user=user, uid=change)
                self.start_state(change)
                lock = User.objects.locked

                def change_before_lock():
                    updates = {"session_version": user.session_version + 1} if change == "version" else {"is_active": False}
                    User.objects.filter(pk=user.pk).update(**updates)
                    return lock()

                with fake_provider_http({"access_token": "at"}, {"sub": change, "email": user.email}), patch(
                    "accounts.views_oauth.User.objects.locked", side_effect=change_before_lock,
                ):
                    response = self.callback(code="c", state=change)
                self.assertEqual(response.url, f"{FRONTEND}/login?oauth_error=account_inactive")
                self.assertFalse(OAuthExchangeCode.objects.filter(user=user).exists())


class OAuthExchangeRevocationTests(TestCase):
    def setUp(self):
        self.user = make_user("oauth_exchange_owner")
        self.code = "one-time-exchange-code"
        OAuthExchangeCode.objects.create(user=self.user, code=self.code)

    def exchange(self):
        client = APIClient()
        bind_oauth_exchange(client, self.code)
        return client.post("/api/v1/auth/oauth/token-exchange/", {"code": self.code}, format="json")

    def test_session_revocation_discards_pending_exchange_codes(self):
        from .session_revocation import revoke_sessions

        revoke_sessions(self.user)
        response = self.exchange()
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("openzev_access", response.cookies)
        self.assertFalse(OAuthExchangeCode.objects.exists())

    def test_inactive_account_cannot_exchange_an_existing_code(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        response = self.exchange()
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("openzev_access", response.cookies)

    def test_revocation_between_code_lookup_and_user_lock_refuses_exchange(self):
        from .session_revocation import revoke_sessions

        lock = User.objects.locked

        # A deterministic interleaving at the view's lock boundary.
        with patch("accounts.views_oauth.User.objects.locked") as acquire:
            def revoke_once():
                acquire.side_effect = lock
                revoke_sessions(self.user)
                return lock()
            acquire.side_effect = revoke_once
            response = self.exchange()
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("openzev_access", response.cookies)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class OAuthExchangeConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = make_user("concurrent_exchange_owner")
        self.code = "concurrent-exchange-code"
        OAuthExchangeCode.objects.create(user=self.user, code=self.code)

    def exchange(self):
        client = APIClient()
        bind_oauth_exchange(client, self.code)
        response = client.post("/api/v1/auth/oauth/token-exchange/", {"code": self.code}, format="json")
        return response.status_code, response.cookies.get("openzev_access")

    def test_concurrent_redemption_mints_at_most_one_session(self):
        responses = _simultaneously(self.exchange, self.exchange)
        self.assertEqual(sorted(status for status, _cookie in responses), [200, 400])
        self.assertFalse(OAuthExchangeCode.objects.exists())

    def test_exchange_racing_revocation_cannot_leave_a_valid_session(self):
        from rest_framework_simplejwt.tokens import AccessToken
        from .session_revocation import revoke_sessions
        from .session_revocation import is_session_current

        response, _ = _simultaneously(
            self.exchange, lambda: revoke_sessions(self.user),
        )
        status, cookie = response
        self.user.refresh_from_db()
        self.assertIn(status, (200, 400))
        if cookie is not None:
            self.assertFalse(is_session_current(AccessToken(cookie.value), self.user))
        self.assertFalse(OAuthExchangeCode.objects.exists())


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class OAuthLinkConcurrencyTests(TransactionTestCase):
    def test_competing_links_only_succeed_for_the_identity_owner(self):
        provider = make_provider()
        users = [make_user(f"concurrent_link_{index}") for index in range(2)]
        clients = {}
        for user in users:
            client = APIClient()
            auth(client, user)
            response = sensitive(client, f"/api/v1/auth/oauth/link/{provider.name}/")
            self.assertEqual(response.status_code, 200)
            clients[user.pk] = client, redirect_state(response)
        from .views_oauth import _lock_provider_revision

        # The provider lock now serializes the actual inserts. Rendezvous
        # just before it, once both callbacks have locked their own user.
        callbacks = Barrier(2)

        def competing_link(provider):
            callbacks.wait(timeout=10)
            return _lock_provider_revision(provider)

        def callback(user_id):
            client, state = clients[user_id]
            response = client.get(f"/api/v1/auth/oauth/callback/{provider.name}/", {
                "code": "provider-code", "state": state,
            })
            return user_id, response.url

        with patch("accounts.views_oauth._exchange_code_for_tokens", return_value={"access_token": "at"}), patch(
            "accounts.views_oauth._fetch_user_info", return_value={"sub": "same-identity", "email": "idp@example.com"},
        ), patch("accounts.views_oauth._lock_provider_revision", side_effect=competing_link):
            results = _simultaneously(*(lambda uid=uid: callback(uid) for uid in clients))
        social = SocialAccount.objects.get(provider=provider, uid="same-identity")
        for user_id, url in results:
            expected = "oauth_linked=true" if user_id == social.user_id else "oauth_error=already_linked_other"
            self.assertEqual(url, f"{FRONTEND}/account?{expected}")
        self.assertEqual(AuditEvent.objects.filter(action_type="oauth.link").count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action_type="oauth.link_refused").count(), 1)
