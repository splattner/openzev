"""Session JWTs across the signing-key cutover (ADR 0075)."""

import jwt
from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from testing.helpers import make_user

from .cookies import ACCESS_COOKIE, REFRESH_COOKIE
from .jwt_utils import make_jwt_for_user

ME = "/api/v1/auth/me/"
REFRESH = "/api/v1/auth/token/refresh/"


class JwtSigningTests(TestCase):
    def setUp(self):
        self.user = make_user("jwt_signing")
        self.client = APIClient()

    def test_login_and_refresh_issue_tokens_for_this_api(self):
        login = self.client.post(
            "/api/v1/auth/token/", {"email": self.user.email, "password": "pass1234"}, format="json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.get(ME).status_code, 200)
        renewal = self.client.post(REFRESH)
        self.assertEqual(renewal.status_code, 200)
        refresh_ids = set()
        for response in (login, renewal):
            for cookie, kind in ((ACCESS_COOKIE, "access"), (REFRESH_COOKIE, "refresh")):
                token = response.cookies[cookie].value
                claims = jwt.decode(
                    token, settings.JWT_SIGNING_KEY, algorithms=["HS256"],
                    issuer=settings.FRONTEND_URL.strip().rstrip("/"), audience="openzev-api",
                )
                self.assertEqual(claims["token_type"], kind)
                self.assertEqual(claims["sv"], self.user.session_version)
                if kind == "access":
                    self.assertEqual(APIClient().get(ME, HTTP_AUTHORIZATION=f"Bearer {token}").status_code, 200)
                else:
                    refresh_ids.add(claims["jti"])
        self.assertEqual(len(refresh_ids), 2)

    def test_old_signatures_and_missing_or_wrong_claims_require_sign_in(self):
        pair = make_jwt_for_user(self.user)
        access = AccessToken(pair["access"]).payload
        refresh = RefreshToken(pair["refresh"]).payload
        for case, key, changes in (
            ("pre-upgrade", settings.SECRET_KEY, {"iss": None, "aud": None}),
            ("Django key with current claims", settings.SECRET_KEY, {}),
            ("no issuer", settings.JWT_SIGNING_KEY, {"iss": None}),
            ("other issuer", settings.JWT_SIGNING_KEY, {"iss": "https://other.example"}),
            ("no audience", settings.JWT_SIGNING_KEY, {"aud": None}),
            ("other audience", settings.JWT_SIGNING_KEY, {"aud": "other-api"}),
        ):
            with self.subTest(case=case):
                client = APIClient()
                for cookie, claims in ((ACCESS_COOKIE, access), (REFRESH_COOKIE, refresh)):
                    payload = {k: v for k, v in (claims | changes).items() if v is not None}
                    client.cookies[cookie] = jwt.encode(payload, key, algorithm="HS256")
                bearer = client.cookies[ACCESS_COOKIE].value
                self.assertEqual(APIClient().get(ME, HTTP_AUTHORIZATION=f"Bearer {bearer}").status_code, 401)
                self.assertEqual(client.get(ME).status_code, 401)
                self.assertEqual(client.get("/api/v1/auth/registration-enabled/").status_code, 200)
                response = client.post(REFRESH)
                self.assertEqual(response.status_code, 401)
                # A late rejection must leave a newer login in another tab untouched.
                self.assertNotIn(ACCESS_COOKIE, response.cookies)
                self.assertNotIn(REFRESH_COOKIE, response.cookies)
