"""Exercise the production names through Django, DRF and the browser sign-in paths."""

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from testing.helpers import make_user

from .jwt_utils import make_jwt_for_user
from .models import UserRole

ACCESS = "__Host-openzev_access"
REFRESH = "__Host-openzev_refresh"
PARKED = ("__Host-openzev_admin_access", "__Host-openzev_admin_refresh")
CSRF = "__Host-csrftoken"
TOKEN = "/api/v1/auth/token/"
ME = "/api/v1/auth/me/"
REFRESH_URL = "/api/v1/auth/token/refresh/"


@override_settings(
    SESSION_COOKIE_SECURE=True, SESSION_COOKIE_NAME="__Host-sessionid",
    CSRF_COOKIE_SECURE=True, CSRF_COOKIE_NAME=CSRF,
)
class BrowserCookieTests(TestCase):
    def setUp(self):
        self.admin = make_user("browser_admin", UserRole.ADMIN)
        self.user = make_user("browser_user")
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.credentials(HTTP_ORIGIN="https://testserver")

    def login(self):
        bootstrap = self.client.get("/api/v1/auth/csrf/", secure=True)
        self.assert_host_cookie(bootstrap.cookies[CSRF])
        response = self.client.post(
            TOKEN, {"username": self.admin.username, "password": "pass1234"},
            format="json", secure=True, HTTP_X_CSRFTOKEN=bootstrap.data["csrfToken"],
        )
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_ORIGIN="https://testserver", HTTP_X_CSRFTOKEN=response.cookies[CSRF].value)
        return response

    def assert_host_cookie(self, cookie):
        self.assertTrue(cookie["secure"])
        self.assertFalse(cookie["domain"])
        self.assertEqual(cookie["path"], "/")
        self.assertEqual(cookie["samesite"], "Lax")

    def test_upgrade_requires_fresh_sign_in_and_retires_legacy_cookies(self):
        tokens = make_jwt_for_user(self.user)
        legacy = {
            "openzev_access": tokens["access"], "openzev_refresh": tokens["refresh"],
            "openzev_admin_access": tokens["access"], "openzev_admin_refresh": tokens["refresh"],
            "csrftoken": "a" * 32,
        }
        for key, value in legacy.items():
            self.client.cookies[key] = value
        self.assertEqual(self.client.get(ME, secure=True).status_code, 401)
        refused = self.client.post(REFRESH_URL, secure=True)
        self.assertEqual(refused.status_code, 401)
        for name in (ACCESS, REFRESH, *PARKED):
            self.assertNotIn(name, refused.cookies)
            self.assertEqual(refused.cookies[name.removeprefix("__Host-")]["max-age"], 0)

        response = self.login()
        for key in legacy:
            self.assertEqual(response.cookies[key]["max-age"], 0)
            self.assertEqual(response.cookies[key]["path"], "/")
        for key in (ACCESS, REFRESH, CSRF):
            self.assert_host_cookie(response.cookies[key])
            self.assertEqual(bool(response.cookies[key]["httponly"]), key != CSRF)

        # Even if both are present, neither the caller nor the refreshed
        # identity may be chosen by the old cookie.
        for key, value in legacy.items():
            self.client.cookies[key] = value
        self.assertEqual(self.client.get(ME, secure=True).data["id"], self.admin.pk)
        self.assertEqual(self.client.post(REFRESH_URL, secure=True).status_code, 200)
        self.assertEqual(self.client.get(ME, secure=True).data["id"], self.admin.pk)

    def test_only_unambiguous_host_cookies_reach_the_api(self):
        def received(pairs):
            header = f"preference=light; {pairs}".encode().decode("latin1")
            return self.client.get(ME, secure=True, HTTP_COOKIE=header).wsgi_request.COOKIES

        for name in (ACCESS, REFRESH, CSRF, "__Host-sessionid", "__Host-openzev_oauth_binding"):
            value = "a" * 32
            pair = f"{name}={value}"
            with self.subTest(name=name):
                self.assertEqual(received(pair), {"preference": "light", name: value})
                for invalid in (f"{pair}; {pair}", f"\u2000{pair}", f"{name} ={value}", f"{pair}; \u2000{pair}"):
                    self.assertEqual(received(invalid), {"preference": "light"})

    def test_legacy_csrf_cannot_authorize_a_write(self):
        self.login()
        self.client.cookies["csrftoken"] = "a" * 32
        self.client.credentials(HTTP_ORIGIN="https://testserver", HTTP_X_CSRFTOKEN="a" * 32)
        self.assertEqual(self.client.post(REFRESH_URL, secure=True).status_code, 403)

    def test_impersonation_restore_and_logout_delete_both_generations(self):
        self.login()
        parked = self.client.post(f"/api/v1/auth/users/{self.user.pk}/impersonate/", secure=True)
        self.assertEqual(parked.status_code, 200)
        for key in PARKED:
            self.assert_host_cookie(parked.cookies[key])
            self.assertTrue(parked.cookies[key]["httponly"])
        self.assertEqual(self.client.get(ME, secure=True).data["id"], self.user.pk)
        restored = self.client.post("/api/v1/auth/users/stop-impersonation/", secure=True)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(self.client.get(ME, secure=True).data["id"], self.admin.pk)
        for key in PARKED:
            self.assert_host_cookie(restored.cookies[key])
            self.assertEqual(restored.cookies[key]["max-age"], 0)

        for key in (ACCESS, REFRESH, *PARKED):
            self.client.cookies[key.removeprefix("__Host-")] = "legacy"
        logout = self.client.post("/api/v1/auth/logout/", secure=True)
        self.assertEqual(logout.status_code, 200)
        for key in (ACCESS, REFRESH, *PARKED):
            self.assert_host_cookie(logout.cookies[key])
            self.assertEqual(logout.cookies[key]["max-age"], 0)
            self.assertEqual(logout.cookies[key.removeprefix("__Host-")]["max-age"], 0)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.session_version, 1)

    def test_invalid_refresh_expires_only_the_main_pair(self):
        self.login()
        self.client.cookies[REFRESH] = "expired"
        response = self.client.post(REFRESH_URL, secure=True)
        self.assertEqual(response.status_code, 401)
        for key in (ACCESS, REFRESH):
            self.assert_host_cookie(response.cookies[key])
            self.assertEqual(response.cookies[key]["max-age"], 0)
        for key in PARKED:
            self.assertNotIn(key, response.cookies)

    def test_invalid_refresh_during_impersonation_expires_both_host_cookie_pairs(self):
        self.login()
        parked = self.client.post(f"/api/v1/auth/users/{self.user.pk}/impersonate/", secure=True)
        self.assertEqual(parked.status_code, 200)
        self.client.cookies[REFRESH] = "expired"
        response = self.client.post(REFRESH_URL, secure=True)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "impersonation_session_expired")
        for key in (ACCESS, REFRESH, *PARKED):
            self.assert_host_cookie(response.cookies[key])
            self.assertEqual(response.cookies[key]["max-age"], 0)
