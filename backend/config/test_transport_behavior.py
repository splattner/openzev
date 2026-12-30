"""Exercise the actual Django transport behavior behind a trusted proxy."""

from pathlib import Path
import runpy

from django.conf import settings
from django.core.handlers.wsgi import WSGIRequest
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.middleware.security import SecurityMiddleware
from django.test import SimpleTestCase, override_settings
from django.urls import path
from gunicorn.config import Config
from gunicorn.http.parser import RequestParser
from gunicorn.http.wsgi import create

from config.client_ip import TrustedProxyMiddleware
from testing.helpers import trusted_proxies


def transport_probe(request):
    if "session" in request.GET:
        request.session["active"] = True
        get_token(request)
    return HttpResponse("ok")


urlpatterns = [path("transport/", transport_probe, name="transport-probe")]


def gunicorn_response(headers):
    """Pass real Gunicorn parsing and WSGI output through Django middleware."""
    # This interaction test follows the Gunicorn version pinned in requirements.txt.
    config = Config()
    deployed_config = runpy.run_path(str(Path(__file__).resolve().parents[1] / "gunicorn.conf.py"))
    config.set("secure_scheme_headers", deployed_config["secure_scheme_headers"])
    peer = ("127.0.0.1", 12345)
    raw_request = (
        "GET /transport/ HTTP/1.1\r\nHost: testserver\r\n"
        + "".join(f"{name}: {value}\r\n" for name, value in headers.items())
        + "\r\n"
    ).encode("ascii")
    request = next(RequestParser(config, [raw_request], peer))
    _, environ = create(request, None, peer, ("127.0.0.1", 8000), config)
    return TrustedProxyMiddleware(SecurityMiddleware(transport_probe))(WSGIRequest(environ))


@override_settings(
    ROOT_URLCONF=__name__,
    ALLOWED_HOSTS=["testserver"],
    SECURE_SSL_REDIRECT=True,
    SECURE_HSTS_SECONDS=31536000,
)
class TransportBehaviorTests(SimpleTestCase):
    def test_plain_http_redirects_to_https(self):
        response = self.client.get("/transport/", secure=False)

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "https://testserver/transport/")
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])

    @override_settings(SECURE_PROXY_SSL_HEADER=None)
    def test_spoofed_forwarded_https_redirects_without_a_trusted_proxy(self):
        response = self.client.get(
            "/transport/",
            secure=False,
            HTTP_X_FORWARDED_PROTO="https",
        )

        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], "https://testserver/transport/")

    def test_trusted_forwarded_https_avoids_redirect_and_sets_hsts(self):
        with trusted_proxies(2):
            response = self.client.get(
                "/transport/", HTTP_X_FORWARDED_FOR="203.0.113.7, 10.0.0.1",
                HTTP_X_FORWARDED_PROTO="https",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Strict-Transport-Security"], "max-age=31536000")

    def test_untrusted_or_incomplete_chain_and_ambiguous_scheme_still_redirect(self):
        with trusted_proxies(2):
            for peer, xff, proto in (
                ("192.0.2.1", "203.0.113.7, 10.0.0.1", "https"),
                ("127.0.0.1", "203.0.113.7, 192.0.2.1", "https"),
                ("127.0.0.1", "10.0.0.1", "https"),
                ("127.0.0.1", "invalid, 10.0.0.1", "https"),
                ("127.0.0.1", "203.0.113.7, 10.0.0.1", "https,http"),
                ("127.0.0.1", "203.0.113.7, 10.0.0.1", "http"),
            ):
                with self.subTest(peer=peer, xff=xff, proto=proto):
                    response = self.client.get(
                        "/transport/", REMOTE_ADDR=peer, HTTP_X_FORWARDED_FOR=xff,
                        HTTP_X_FORWARDED_PROTO=proto, HTTP_OPENZEV_FORWARDED_PROTO="https",
                    )
                    self.assertEqual(response.status_code, 301)
                    self.assertNotIn("Strict-Transport-Security", response)

    def test_untrusted_headers_cannot_downgrade_real_https(self):
        with trusted_proxies(1):
            response = self.client.get(
                "/transport/", secure=True, REMOTE_ADDR="192.0.2.1", HTTP_X_FORWARDED_PROTO="http",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Strict-Transport-Security"], "max-age=31536000")

    def test_production_template_defers_hsts_to_the_edge(self):
        template = Path(__file__).resolve().parents[1] / ".env.production.example"
        self.assertIn("SECURE_HSTS_SECONDS=0", template.read_text().splitlines())
        with override_settings(SECURE_HSTS_SECONDS=0):
            self.assertNotIn("Strict-Transport-Security", self.client.get("/transport/", secure=True))

    def test_cookie_names_are_checked_before_session_and_csrf(self):
        guard = settings.MIDDLEWARE.index("accounts.cookies.browser_cookie_middleware")
        for middleware in ("django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.csrf.CsrfViewMiddleware"):
            self.assertLess(guard, settings.MIDDLEWARE.index(middleware))

    @override_settings(
        SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies",
        SESSION_COOKIE_SECURE=True, SESSION_COOKIE_NAME="__Host-sessionid",
        CSRF_COOKIE_SECURE=True, CSRF_COOKIE_NAME="__Host-csrftoken",
    )
    def test_django_replaces_legacy_session_and_csrf_cookies(self):
        self.client.cookies["sessionid"] = "legacy"
        self.client.cookies["csrftoken"] = "a" * 32
        response = self.client.get("/transport/?session=1", secure=True)
        for name in ("sessionid", "csrftoken"):
            cookie = response.cookies["__Host-" + name]
            self.assertTrue(cookie["secure"])
            self.assertEqual(cookie["path"], "/")
            self.assertFalse(cookie["domain"])
            self.assertEqual(bool(cookie["httponly"]), name == "sessionid")
            self.assertEqual(response.cookies[name]["max-age"], 0)

    @override_settings(SECURE_PROXY_SSL_HEADER=None)
    def test_gunicorn_cannot_bypass_disabled_proxy_trust(self):
        for name, value in (
            ("X-Forwarded-Proto", "https"),
            ("X-Forwarded-SSL", "on"),
            ("X-Forwarded-Protocol", "ssl"),
        ):
            with self.subTest(header=name):
                response = gunicorn_response({name: value})
                self.assertEqual(response.status_code, 301)
                self.assertNotIn("Strict-Transport-Security", response)

    def test_gunicorn_preserves_django_trusted_https_detection(self):
        with trusted_proxies(1):
            response = gunicorn_response({
                "X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https", "X-Forwarded-SSL": "off",
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Strict-Transport-Security"], "max-age=31536000")
