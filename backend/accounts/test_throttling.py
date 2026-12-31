"""Rate limits on the public auth endpoints.

Each public auth write endpoint carries a per-IP budget. The rest of the
suite runs with these rates disabled (``settings_test``); these tests
patch the rates onto the throttle classes, because DRF snapshots
``DEFAULT_THROTTLE_RATES`` onto ``SimpleRateThrottle`` at import time and
``override_settings`` cannot reach it.
"""

import os
import runpy
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from config import settings as production_settings

from .throttling import (
    ApiKeyRateThrottle,
    AuthLoginThrottle,
    AuthOAuthExchangeThrottle,
    AuthOAuthInitiateThrottle,
    AuthRefreshThrottle,
    AuthRegisterThrottle,
    AuthVerifyThrottle,
    ImportThrottle,
    TransferArchiveThrottle,
)
from .test_api_keys import create_api_key
from accounts.models import UserRole
from testing.helpers import authenticate as auth, make_user, trusted_proxies

LOGIN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"
REGISTER = "/api/v1/auth/register/"
VERIFY = "/api/v1/auth/verify-email/"
OAUTH_INITIATE = "/api/v1/auth/oauth/login/bogus-provider/"
OAUTH_EXCHANGE = "/api/v1/auth/oauth/token-exchange/"
IMPORT_CSV = "/api/v1/metering/import/csv/"
INSPECT_ARCHIVE = "/api/v1/zev/zevs/inspect-archive/"


@mock.patch.object(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "3/hour"})
@mock.patch.object(AuthRefreshThrottle, "THROTTLE_RATES", {"auth_refresh": "3/hour"})
@mock.patch.object(AuthRegisterThrottle, "THROTTLE_RATES", {"auth_register": "3/hour"})
@mock.patch.object(AuthVerifyThrottle, "THROTTLE_RATES", {"auth_verify": "3/hour"})
@mock.patch.object(AuthOAuthInitiateThrottle, "THROTTLE_RATES", {"auth_oauth_initiate": "3/hour"})
@mock.patch.object(AuthOAuthExchangeThrottle, "THROTTLE_RATES", {"auth_oauth_exchange": "3/hour"})
class AuthEndpointThrottleTests(TestCase):
    """Each public auth endpoint is capped per client IP."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def tearDown(self):
        cache.clear()

    def test_login_past_its_budget_gets_429(self):
        for _ in range(3):
            response = self.client.post(
                LOGIN, {"username": "nobody", "password": "wrong"}, format="json"
            )
            self.assertNotEqual(response.status_code, 429)
        response = self.client.post(
            LOGIN, {"username": "nobody", "password": "wrong"}, format="json"
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "throttled")
        self.assertTrue(response.data["detail"].strip())
        self.assertEqual(response.data["params"], {"wait_seconds": int(response["Retry-After"])})

    def test_refresh_past_its_budget_gets_429(self):
        for _ in range(3):
            response = self.client.post(REFRESH, format="json")
            self.assertNotEqual(response.status_code, 429)
        self.assertEqual(self.client.post(REFRESH, format="json").status_code, 429)

    def test_register_past_its_budget_gets_429(self):
        for i in range(3):
            response = self.client.post(
                REGISTER, {"email": f"spam{i}@example.com"}, format="json"
            )
            self.assertNotEqual(response.status_code, 429)
        self.assertEqual(
            self.client.post(REGISTER, {"email": "spam3@example.com"}, format="json").status_code,
            429,
        )

    def test_verify_email_past_its_budget_gets_429(self):
        for _ in range(3):
            response = self.client.post(VERIFY, {"token": "bogus"}, format="json")
            self.assertNotEqual(response.status_code, 429)
        self.assertEqual(
            self.client.post(VERIFY, {"token": "bogus"}, format="json").status_code,
            429,
        )

    def test_oauth_login_initiate_past_its_budget_gets_429(self):
        for _ in range(3):
            response = self.client.post(OAUTH_INITIATE, {}, format="json")
            self.assertNotEqual(response.status_code, 429)
        self.assertEqual(self.client.post(OAUTH_INITIATE, {}, format="json").status_code, 429)

    def test_oauth_token_exchange_past_its_budget_gets_429(self):
        for _ in range(3):
            response = self.client.post(OAUTH_EXCHANGE, {"code": "bogus"}, format="json")
            self.assertNotEqual(response.status_code, 429)
        self.assertEqual(
            self.client.post(OAUTH_EXCHANGE, {"code": "bogus"}, format="json").status_code,
            429,
        )

    def test_each_endpoint_has_its_own_budget(self):
        for _ in range(4):
            self.client.post(LOGIN, {"username": "nobody", "password": "wrong"}, format="json")
        self.assertEqual(
            self.client.post(LOGIN, {"username": "nobody", "password": "wrong"}, format="json").status_code,
            429,
        )
        # Exhausting login must not cost refresh or registration their budgets.
        self.assertNotEqual(self.client.post(REFRESH, format="json").status_code, 429)
        self.assertNotEqual(
            self.client.post(REGISTER, {"email": "fresh@example.com"}, format="json").status_code,
            429,
        )


@mock.patch.object(ImportThrottle, "THROTTLE_RATES", {"import": "3/hour"})
@mock.patch.object(TransferArchiveThrottle, "THROTTLE_RATES", {"transfer_import": "3/hour"})
class UploadEndpointThrottleTests(TestCase):
    """Metering and participant imports and transfer archives are capped per user.

    Unlike the auth endpoints these need an authenticated request — DRF checks
    permissions before throttles, so an anonymous 401/403 would never reach
    the counter. The bodies are invalid on purpose: a 400 still consumes the
    budget, which is what is being asserted.
    """

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin = make_user("throttle_upload_admin", UserRole.ADMIN)
        auth(self.client, self.admin)

    def tearDown(self):
        cache.clear()

    def test_import_past_its_budget_gets_429(self):
        for _ in range(3):
            self.assertNotEqual(self.client.post(IMPORT_CSV, format="multipart").status_code, 429)
        self.assertEqual(self.client.post(IMPORT_CSV, format="multipart").status_code, 429)

    def test_transfer_archive_past_its_budget_gets_429(self):
        for _ in range(3):
            self.assertNotEqual(self.client.post(INSPECT_ARCHIVE, format="multipart").status_code, 429)
        self.assertEqual(self.client.post(INSPECT_ARCHIVE, format="multipart").status_code, 429)

    def test_import_and_transfer_have_separate_budgets(self):
        for _ in range(4):
            self.client.post(IMPORT_CSV, format="multipart")
        self.assertEqual(self.client.post(IMPORT_CSV, format="multipart").status_code, 429)
        # Participant imports share the import budget.
        for action in ("preview", "confirm"):
            url = f"/api/v1/zev/participants/import-{action}/"
            self.assertEqual(self.client.post(url, format="multipart").status_code, 429)
        # Exhausting the import budget leaves the archive budget untouched.
        self.assertNotEqual(self.client.post(INSPECT_ARCHIVE, format="multipart").status_code, 429)

    @mock.patch.object(ApiKeyRateThrottle, "THROTTLE_RATES", {"api_key": "3/hour"})
    @mock.patch.object(ImportThrottle, "THROTTLE_RATES", {"import": "50/hour"})
    def test_import_requests_still_count_against_the_api_key_budget(self):
        # View-level ``throttle_classes`` replace DEFAULT_THROTTLE_CLASSES, so
        # the import view has to list ApiKeyRateThrottle itself or
        # key-authenticated requests stop counting against the key budget.
        client = APIClient()
        full_key = create_api_key(self.admin)[1]
        client.credentials(HTTP_AUTHORIZATION=f"Api-Key {full_key}")
        for _ in range(3):
            self.assertNotEqual(client.post(IMPORT_CSV, format="multipart").status_code, 429)
        self.assertEqual(client.post(IMPORT_CSV, format="multipart").status_code, 429)


class McpSubrequestThrottleTests(TestCase):
    """A tool's in-process sub-requests (mcp_server/dispatch.py) must not
    each cost their own throttle hit — SPEC-2026-mcp-server §7: "one MCP
    call costs one throttle hit regardless of fan-out." Exercised through
    the real endpoint with ``period_readiness``, which makes two sub-requests
    per call (readiness + attention).
    """

    MCP_URL = "/api/v1/mcp/"

    def setUp(self):
        cache.clear()
        from accounts.models import FeatureFlag

        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.MCP_SERVER_ENABLED, defaults={"enabled": True}
        )
        self.admin = make_user("throttle_mcp_admin", UserRole.ADMIN)
        from testing.factories import ZevFactory

        self.zev = ZevFactory(owner=self.admin)

    def tearDown(self):
        cache.clear()

    def _call(self, client, call_id):
        return client.post(
            self.MCP_URL,
            {
                "jsonrpc": "2.0",
                "id": call_id,
                "method": "tools/call",
                "params": {"name": "period_readiness", "arguments": {"zev_id": str(self.zev.id)}},
            },
            format="json",
        )

    @mock.patch.object(ApiKeyRateThrottle, "THROTTLE_RATES", {"api_key": "2/hour"})
    def test_one_mcp_call_costs_one_throttle_hit_regardless_of_fan_out(self):
        client = APIClient()
        full_key = create_api_key(self.admin)[1]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {full_key}")

        # Budget is 2; each call makes 2 sub-requests. If a sub-request
        # counted too, the very first call would already exhaust it.
        self.assertNotEqual(self._call(client, 1).status_code, 429)
        self.assertNotEqual(self._call(client, 2).status_code, 429)
        self.assertEqual(self._call(client, 3).status_code, 429)


@mock.patch.object(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "2/hour"})
class ForwardedForThrottleTests(TestCase):
    """X-Forwarded-For must not let a client mint fresh throttle buckets."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def _login(self, **extra):
        return self.client.post(
            LOGIN, {"username": "nobody", "password": "wrong"}, format="json", **extra
        )

    def test_configured_zero_hops_prevents_header_spoofing(self):
        # Load the real environment-to-middleware and DRF wiring.
        with mock.patch.dict(os.environ, {"NUM_PROXIES": "0"}):
            configured = runpy.run_path(production_settings.__file__)
        with override_settings(
            NUM_PROXIES=configured["NUM_PROXIES"],
            TRUSTED_PROXY_CIDRS=configured["TRUSTED_PROXY_CIDRS"],
            SECURE_PROXY_SSL_HEADER=configured.get("SECURE_PROXY_SSL_HEADER"),
            REST_FRAMEWORK=configured["REST_FRAMEWORK"],
        ):
            responses = [
                self._login(
                    REMOTE_ADDR="192.0.2.10", HTTP_X_FORWARDED_FOR=f"198.51.100.{i}"
                )
                for i in range(3)
            ]
        self.assertEqual([response.status_code for response in responses], [401, 401, 429])

    def test_spoofed_xff_does_not_reset_budget_without_trusted_proxy(self):
        with trusted_proxies(0):
            for i in range(2):
                response = self._login(
                    REMOTE_ADDR="192.0.2.10", HTTP_X_FORWARDED_FOR=f"198.51.100.{i}"
                )
                self.assertNotEqual(response.status_code, 429)
            response = self._login(
                REMOTE_ADDR="192.0.2.10", HTTP_X_FORWARDED_FOR="198.51.100.99"
            )
            self.assertEqual(response.status_code, 429)

    def test_bucket_follows_rightmost_entry_with_one_trusted_proxy(self):
        with trusted_proxies(1):
            for xff in ("192.0.2.1, 203.0.113.7", "192.0.2.99, 203.0.113.7"):
                response = self._login(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=xff)
                self.assertNotEqual(response.status_code, 429)
            # Same right-most entry behind fresh left-most garbage: same bucket.
            response = self._login(
                REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="192.0.2.123, 203.0.113.7"
            )
            self.assertEqual(response.status_code, 429)
            # With one trusted hop the middleware selects the right-most entry.
            response = self._login(
                REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="192.0.2.1, 203.0.113.8"
            )
            self.assertNotEqual(response.status_code, 429)

    def test_two_proxies_keep_clients_separate_and_ignore_untrusted_prefixes(self):
        with trusted_proxies(2):
            for address, alias, other in (
                ("2001:db8::1", "2001:DB8:0::1", "2001:db8:0:1::2"),
                ("192.0.2.1", "::ffff:192.0.2.1", "192.0.2.2"),
            ):
                with self.subTest(address=address):
                    statuses = [
                        self._login(HTTP_X_FORWARDED_FOR=f"{client}, 10.0.0.1").status_code
                        for client in (address, alias, f"203.0.113.9, {address}", other)
                    ]
                    self.assertEqual(statuses, [401, 401, 429, 401])

    def test_invalid_headers_and_direct_peers_cannot_rotate_buckets(self):
        with trusted_proxies(2):
            for peer, values in (
                ("127.0.0.1", ("bad", "other", "fe80::1%eth0")),
                ("192.0.2.1", ("203.0.113.1", "203.0.113.2", "203.0.113.3")),
            ):
                with self.subTest(peer=peer):
                    statuses = [
                        self._login(REMOTE_ADDR=peer, HTTP_X_FORWARDED_FOR=f"{value}, 10.0.0.1").status_code
                        for value in values
                    ]
                    self.assertEqual(statuses, [401, 401, 429])
