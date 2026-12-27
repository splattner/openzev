"""Cookie-auth and OAuth exchange edge-case tests.

These tests protect the httpOnly-cookie migration and OAuth exchange boundary:
refresh/logout/token-exchange should never leak JWTs in JSON response bodies and
one-time OAuth exchange codes must be consumed exactly once.
"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import DatabaseError
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import OAuthExchangeCode
from audit.models import AuditEvent
from testing.factories import ParticipantUserFactory
from testing.helpers import bind_oauth_exchange

pytestmark = pytest.mark.django_db


def test_token_refresh_requires_refresh_cookie():
    client = APIClient()

    response = client.post("/api/v1/auth/token/refresh/")

    assert response.status_code == 401
    assert response["Cache-Control"] == "private, no-store"
    assert response.data["detail"] == "Refresh token not found."


def test_token_refresh_sets_cookies_without_returning_tokens():
    user = ParticipantUserFactory()
    refresh = RefreshToken.for_user(user)
    client = APIClient()
    client.cookies["openzev_refresh"] = str(refresh)

    response = client.post("/api/v1/auth/token/refresh/")

    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert response.data == {"detail": "Token refreshed."}
    assert "openzev_access" in response.cookies
    assert "openzev_refresh" in response.cookies
    assert response.cookies["openzev_access"]["httponly"]
    assert response.cookies["openzev_refresh"]["httponly"]
    assert "access" not in response.data
    assert "refresh" not in response.data


def test_logout_clears_user_and_admin_impersonation_cookies():
    client = APIClient()
    for cookie_name in (
        "openzev_access",
        "openzev_refresh",
        "openzev_admin_access",
        "openzev_admin_refresh",
    ):
        client.cookies[cookie_name] = "token"

    response = client.post("/api/v1/auth/logout/")

    assert response.status_code == 200
    assert response.data == {"detail": "Logged out."}
    for cookie_name in (
        "openzev_access",
        "openzev_refresh",
        "openzev_admin_access",
        "openzev_admin_refresh",
    ):
        assert cookie_name in response.cookies
        assert response.cookies[cookie_name].value == ""
        assert response.cookies[cookie_name]["max-age"] == 0


def test_oauth_token_exchange_sets_cookies_and_consumes_code_once():
    user = ParticipantUserFactory()
    exchange_code = OAuthExchangeCode.objects.create(code="one-time-code", user=user)
    client = APIClient()
    bind_oauth_exchange(client, exchange_code.code)

    response = client.post("/api/v1/auth/oauth/token-exchange/", {"code": exchange_code.code}, format="json")

    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert response.data == {"detail": "Login successful."}
    assert "openzev_access" in response.cookies
    assert "openzev_refresh" in response.cookies
    assert response.cookies["openzev_access"]["httponly"]
    assert "access" not in response.data
    assert "refresh" not in response.data
    assert not OAuthExchangeCode.objects.filter(pk=exchange_code.pk).exists()

    second_response = client.post("/api/v1/auth/oauth/token-exchange/", {"code": exchange_code.code}, format="json")
    assert second_response.status_code == 400
    assert second_response.data["detail"] == "Invalid or expired code."


def test_oauth_token_exchange_stamps_last_login():
    user = ParticipantUserFactory()
    assert user.last_login is None
    exchange_code = OAuthExchangeCode.objects.create(code="last-login-code", user=user)
    client = APIClient()
    bind_oauth_exchange(client, exchange_code.code)

    client.post("/api/v1/auth/oauth/token-exchange/", {"code": exchange_code.code}, format="json")

    user.refresh_from_db()
    assert user.last_login is not None


@pytest.mark.django_db(transaction=True)
def test_oauth_exchange_can_retry_after_sign_in_audit_failure():
    user = ParticipantUserFactory()
    code = OAuthExchangeCode.objects.create(code="retryable-exchange", user=user)
    url = "/api/v1/auth/oauth/token-exchange/"
    client = APIClient(raise_request_exception=False)
    bind_oauth_exchange(client, code.code)

    with patch("accounts.sign_in.record_audit_event", side_effect=DatabaseError("audit unavailable")) as audit:
        failed = client.post(url, {"code": code.code}, format="json")
    audit.assert_called_once()
    assert audit.call_args.kwargs["action_type"] == "auth.login"
    assert failed.status_code == 500
    assert failed["Cache-Control"] == "private, no-store"
    assert "openzev_access" not in failed.cookies
    assert "openzev_refresh" not in failed.cookies
    user.refresh_from_db()
    assert user.last_login is None
    assert not AuditEvent.objects.filter(action_type="auth.login", actor_user=user).exists()
    assert OAuthExchangeCode.objects.filter(pk=code.pk).exists()

    redeemed = client.post(url, {"code": code.code}, format="json")
    assert redeemed.status_code == 200
    assert "openzev_access" in redeemed.cookies
    assert "openzev_refresh" in redeemed.cookies
    assert not OAuthExchangeCode.objects.filter(pk=code.pk).exists()
    assert AuditEvent.objects.filter(action_type="auth.login", actor_user=user).count() == 1
    user.refresh_from_db()
    assert user.last_login is not None
    assert client.post(url, {"code": code.code}, format="json").status_code == 400


def test_oauth_token_exchange_rejects_expired_code_and_deletes_it():
    user = ParticipantUserFactory()
    exchange_code = OAuthExchangeCode.objects.create(code="expired-code", user=user)
    OAuthExchangeCode.objects.filter(pk=exchange_code.pk).update(created_at=timezone.now() - timedelta(seconds=61))
    client = APIClient()
    bind_oauth_exchange(client, exchange_code.code)

    response = client.post("/api/v1/auth/oauth/token-exchange/", {"code": exchange_code.code}, format="json")

    assert response.status_code == 400
    assert response.data["detail"] == "Code has expired."
    assert not OAuthExchangeCode.objects.filter(pk=exchange_code.pk).exists()


def test_oauth_token_exchange_requires_code():
    client = APIClient()

    for body in ({}, [1], {"code": 1}):
        response = client.post("/api/v1/auth/oauth/token-exchange/", body, format="json")

        assert response.status_code == 400, body
        assert response.data["detail"] == ("code is required." if isinstance(body, dict) else "Expected a JSON object.")
