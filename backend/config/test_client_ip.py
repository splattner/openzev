"""The middleware, audit and every DRF per-IP throttle share one address."""

import json
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, SimpleTestCase, override_settings
from rest_framework.throttling import SimpleRateThrottle

from audit.middleware import AuditRequestContextMiddleware
from config.client_ip import TrustedProxyMiddleware, client_ip, trusted_proxy_networks
from config.logging import SafeFormatter
from testing.helpers import trusted_proxies


class ClientIpTests(SimpleTestCase):
    class AgreementThrottle(SimpleRateThrottle):
        scope = "client_ip_agreement"
        THROTTLE_RATES = {"client_ip_agreement": "100/hour"}

    def assert_identity(self, peer, forwarded, expected):
        request = RequestFactory().get(
            "/", REMOTE_ADDR=peer, HTTP_X_REAL_IP="203.0.113.199",
            HTTP_FORWARDED="for=203.0.113.199", HTTP_AUTHORIZATION="Bearer test",
        )
        if forwarded is not None:
            request.META["HTTP_X_FORWARDED_FOR"] = forwarded

        middleware = TrustedProxyMiddleware(AuditRequestContextMiddleware(lambda r: r))
        result = middleware(request)
        if expected is None:
            self.assertNotIn("REMOTE_ADDR", result.META)
        self.assertEqual(result.audit_ip_address, expected)
        self.assertEqual(client_ip(result), expected)
        self.assertEqual(self.AgreementThrottle().get_ident(result), expected)
        for field in ("X-Forwarded-For", "Forwarded", "X-Real-IP", "X-Forwarded-Proto"):
            self.assertNotIn(field, result.headers)
        self.assertEqual(result.headers["Authorization"], "Bearer test")

    def test_direct_connections_ignore_forwarding_even_with_configured_networks(self):
        with trusted_proxies(0):
            self.assert_identity("10.0.0.1", "198.51.100.1", "10.0.0.1")
        with trusted_proxies(2):
            self.assert_identity("192.0.2.10", "198.51.100.1, 10.0.0.1", "192.0.2.10")

    def test_only_trusted_suffix_is_used(self):
        with trusted_proxies(1):
            self.assert_identity("10.0.0.1", "192.0.2.1, 203.0.113.7", "203.0.113.7")
        with trusted_proxies(2):
            self.assert_identity("127.0.0.1", "bad, 203.0.113.7, 10.0.0.1", "203.0.113.7")
            self.assert_identity("127.0.0.1", "198.51.100.1, 192.0.2.10", "192.0.2.10")

    def test_missing_or_invalid_hop_stops_at_last_verified_peer(self):
        with trusted_proxies(2):
            for value in (None, "", " ", "bad", "198.51.100.1, invalid", "198.51.100.1,"):
                with self.subTest(value=value):
                    self.assert_identity("127.0.0.1", value, "127.0.0.1")
            for value in ("10.0.0.1", ", 10.0.0.1", "invalid, 10.0.0.1", "fe80::1%eth0, 10.0.0.1",
                          "192.0.2.5:443, 10.0.0.1", "[2001:db8::1], 10.0.0.1"):
                with self.subTest(value=value):
                    self.assert_identity("127.0.0.1", value, "10.0.0.1")

    def test_invalid_socket_address_never_trusts_forwarding(self):
        for hops in (0, 1):
            with trusted_proxies(hops):
                for value in (None, "", "invalid", "fe80::1%eth0"):
                    with self.subTest(hops=hops, peer=value):
                        self.assert_identity(value, "198.51.100.1", None)

    def test_stale_scheme_marker_cannot_survive_a_new_trust_check(self):
        with trusted_proxies(1):
            for peer in ("10.0.0.1", "192.0.2.1"):
                with self.subTest(peer=peer):
                    request = RequestFactory().get(
                        "/", REMOTE_ADDR=peer, HTTP_X_FORWARDED_FOR="198.51.100.1",
                        HTTP_X_FORWARDED_PROTO="http",
                    )
                    request.META["openzev.forwarded_proto"] = "https"
                    TrustedProxyMiddleware(lambda r: r)(request)
                    self.assertFalse(request.is_secure())
                    self.assertNotIn("openzev.forwarded_proto", request.META)
                    self.assertNotIn("HTTP_X_FORWARDED_PROTO", request.META)

    def test_ipv6_and_mapped_ipv4_use_canonical_throttle_and_audit_addresses(self):
        with trusted_proxies(2, "2001:db8:1::/64, 10.0.0.1"):
            self.assert_identity("2001:db8:1::a", " 2001:DB8:0::1 , ::ffff:10.0.0.1", "2001:db8::1")
            self.assert_identity("2001:db8:1::a", "::ffff:192.0.2.5, 10.0.0.1", "192.0.2.5")

    def test_invalid_network_configuration_is_rejected(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "TRUSTED_PROXY_CIDRS"):
            trusted_proxy_networks("invalid", 0)
        for value in ("", "*", "10.0.0.1\n", "0.0.0.0/0", "::/0", "10.0.0.1/8", "10.0.0.1,", "fe80::1%eth0", "proxy",
                      "::ffff:10.0.0.1", "::ffff:10.0.0.0/120", "::ffff:0:0/96"):
            with self.subTest(value=value), self.assertRaisesMessage(ImproperlyConfigured, "TRUSTED_PROXY_CIDRS"):
                trusted_proxy_networks(value, 1)

    def test_chain_warnings_are_bounded_and_exclude_addresses_and_headers(self):
        middleware = TrustedProxyMiddleware(lambda r: r)
        with (
            trusted_proxies(2),
            patch("config.client_ip.monotonic", side_effect=[0, 59, 60]),
            self.assertLogs("config.client_ip", level="WARNING") as warnings,
        ):
            for value in ("private, 10.0.0.1", "10.0.0.1", "private, 192.0.2.10"):
                middleware(RequestFactory().get("/", HTTP_X_FORWARDED_FOR=value))

        first, second = [json.loads(SafeFormatter("json").format(record)) for record in warnings.records]
        self.assertEqual(first["error"]["code"], "proxy_address_invalid")
        self.assertEqual(second["error"]["code"], "proxy_untrusted")
        for event in (first, second):
            self.assertEqual(event["event"]["action"], "proxy-chain-rejected")
            self.assertEqual(event["openzev"], {"proxy_hop": 2})
            for value in ("private", "10.0.0.1", "127.0.0.1", "192.0.2.10"):
                self.assertNotIn(value, json.dumps(event))

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_short_chain_and_missing_or_ambiguous_scheme_have_distinct_warnings(self):
        with trusted_proxies(2):
            for xff, proto, reason, hop in (
                ("", "https", "proxy_chain_short", 1),
                ("10.0.0.1", "https", "proxy_chain_short", 2),
                ("192.0.2.1, 10.0.0.1", None, "proxy_scheme_invalid", 2),
                ("192.0.2.1, 10.0.0.1", "", "proxy_scheme_invalid", 2),
                ("192.0.2.1, 10.0.0.1", "https,http", "proxy_scheme_invalid", 2),
            ):
                request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR=xff)
                if proto is not None:
                    request.META["HTTP_X_FORWARDED_PROTO"] = proto
                with (
                    self.subTest(xff=xff, proto=proto),
                    self.assertLogs("config.client_ip", level="WARNING") as warnings,
                ):
                    TrustedProxyMiddleware(lambda r: r)(request)
                self.assertFalse(request.is_secure())
                self.assertEqual(warnings.records[0].error_code, reason)
                self.assertEqual(warnings.records[0].proxy_hop, hop)

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_missing_scheme_is_quiet_when_http_is_allowed(self):
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="192.0.2.1")
        with trusted_proxies(1), self.assertNoLogs("config.client_ip", level="WARNING"):
            TrustedProxyMiddleware(lambda r: r)(request)
            self.assertFalse(request.is_secure())
            self.assertEqual(client_ip(request), "192.0.2.1")
