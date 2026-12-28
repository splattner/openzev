"""Exercise password throttling through the real token view and shared cache."""
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from django.core.cache import caches
from django.db import connection, connections
from redis.client import Pipeline
from redis.exceptions import RedisError, WatchError
from rest_framework.test import APIClient
from rest_framework_simplejwt.serializers import TokenObtainSerializer

from accounts import login_limits, password_reset
from accounts.models import User, WebAuthnCredential
from accounts.throttling import AuthLoginThrottle, AuthMfaThrottle
from audit.models import AuditEvent
from config import settings as production_settings
from testing.helpers import make_user, trusted_proxies

LOGIN = "/api/v1/auth/token/"


@pytest.fixture(autouse=True)
def limits(settings, monkeypatch):
    settings.SECRET_KEY = "test-password-limit-slots"
    settings.LOGIN_FAILURE_DELAYS = production_settings.LOGIN_FAILURE_DELAYS
    settings.CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": uuid4().hex,
    }}
    monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "40/hour"})
    clock = Mock(return_value=1000)
    monkeypatch.setattr(login_limits, "time", clock)
    return clock


def login(*, ip="192.0.2.1", forwarded="", password="wrong", **fields):
    return APIClient().post(
        LOGIN, {**fields, "password": password}, format="json",
        REMOTE_ADDR=ip, HTTP_X_FORWARDED_FOR=forwarded,
    )


def assert_wait(response, seconds):
    assert response.status_code == 429
    assert response.data["code"] == "throttled"
    assert response.data["params"] == {"wait_seconds": seconds}
    assert response["Retry-After"] == str(seconds)
    assert "openzev_access" not in response.cookies


def use_valkey(settings):
    url = os.environ.get("TEST_VALKEY_URL")
    if not url:
        pytest.skip("TEST_VALKEY_URL enables the production cache integration")
    settings.CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": url, "KEY_PREFIX": "login-test-" + uuid4().hex,
    }}


@pytest.mark.django_db
class TestPasswordLimits:
    def test_progressive_wait_is_bounded_and_denials_do_not_restart_it(self, limits):
        user = make_user("progressive")
        for _ in range(4):
            assert login(username=user.username).status_code == 401
        for delay in (2, 4, 8, 16, 30, 30):
            assert login(username=user.username).status_code == 401
            with patch.object(User, "check_password") as check:
                assert_wait(login(username=user.username, password="pass1234"), delay)
                limits.return_value += delay - 0.25
                assert_wait(login(username=user.username), 1)
                check.assert_not_called()
            limits.return_value += 0.25
        assert AuditEvent.objects.filter(action_type="auth.login_failed").count() == 10
        limits.return_value += 900
        for _ in range(5):
            assert login(username=user.username).status_code == 401
        assert_wait(login(username=user.username), 2)

    def test_expiring_older_attempts_does_not_shorten_an_active_wait(self, limits):
        user = make_user("boundary")
        for _ in range(4):
            assert login(email=user.email).status_code == 401
        limits.return_value += 899
        assert login(email=user.email).status_code == 401
        assert_wait(login(email=user.email), 2)
        limits.return_value += 1
        assert_wait(login(email=user.email), 1)
        with patch.object(User, "check_password") as check:
            assert login(username=user.username, password="pass1234").status_code == 401
            check.assert_not_called()
        limits.return_value += 1
        assert login(email=user.email, password="pass1234").status_code == 200

    def test_private_budget_combines_aliases_and_never_links_them_in_responses(self, limits):
        user = make_user("CaseSensitive")
        for i in range(5):
            fields = {"email": f" {user.email.upper()} ", "username": "ignored"} if i % 2 else {
                "username": f" {user.username} ",
            }
            assert login(ip=f"192.0.2.{i}", **fields).status_code == 401
        with (
            patch.object(User, "check_password") as check,
            patch.object(User, "set_password") as dummy,
            patch.object(login_limits, "record_rejection") as rejected,
        ):
            hidden = login(email=user.email, password="pass1234")
            unknown = login(email="absent@example.org", password="pass1234")
            assert hidden.status_code == unknown.status_code == 401
            assert hidden.json() == unknown.json()
            assert hidden["WWW-Authenticate"] == unknown["WWW-Authenticate"]
            assert "Retry-After" not in hidden and "openzev_access" not in hidden.cookies
            check.assert_not_called()
            assert dummy.call_count == 2
            rejected.assert_called_once_with("auth_login")
        event = AuditEvent.objects.get(action_type="auth.login_failed", metadata_json__reason="password_throttled")
        assert event.zev_id is None and event.actor_user_id is None
        assert event.target_display == user.email
        limits.return_value += 2
        assert login(email=user.email, password="pass1234").status_code == 200
        # The email success is invisible to observers of the username.
        for _ in range(2):
            assert login(username=user.username).status_code == 401
        assert_wait(login(username=user.username), 2)
        assert login(email=user.email, password="pass1234").status_code == 200

    def test_active_inactive_and_missing_addresses_share_the_public_contract(self):
        active = make_user("active_login")
        inactive = make_user("inactive_login")
        User.objects.filter(pk=inactive.pk).update(is_active=False)
        for i in range(6):
            responses = [
                login(email=email.upper() if i % 2 else email, ip=f"198.51.100.{i}")
                for email in (active.email, inactive.email, "unknown@example.org")
            ]
            assert len({r.status_code for r in responses}) == 1
            assert responses[0].json() == responses[1].json() == responses[2].json()
            if i < 5:
                assert responses[0].status_code == 401
            else:
                for response in responses:
                    assert_wait(response, 2)

    @pytest.mark.parametrize("plain,variant", [("k", "K"), ("s", "ſ"), ("i", "ı")])
    def test_public_wait_is_independent_of_database_case_rules(self, plain, variant):
        make_user(plain + "known")
        for index in range(12):
            initial = variant if index % 2 else plain
            known = login(email=f"{initial}known@example.com")
            missing = login(email=f"{initial}missing@example.com")
            assert known.status_code == missing.status_code
            assert known.json() == missing.json()
            if index >= (5 if variant.lower() == plain else 10):
                assert_wait(known, 2)
                assert_wait(missing, 2)
            else:
                assert known.status_code == 401

    @pytest.mark.parametrize("field,new", [("username", "replacement"), ("email", "new@example.org")])
    def test_renamed_alias_keeps_only_the_private_delay(self, field, new, limits):
        user = make_user("original")
        for _ in range(5):
            assert login(**{field: getattr(user, field)}).status_code == 401
        User.objects.filter(pk=user.pk).update(**{field: new})
        with patch.object(User, "check_password") as check:
            assert login(**{field: new}, password="pass1234").status_code == 401
            check.assert_not_called()
        limits.return_value += 2
        assert login(**{field: new}, password="pass1234").status_code == 200

    def test_accounts_stay_independent_and_ip_budget_survives_success(self, limits, monkeypatch):
        monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "7/hour"})
        first = make_user("Second")
        other = User.objects.create_user(username="second", email="other@example.org", password="pass1234")
        # Case-sensitive usernames are distinct even if the emails cannot be.
        for _ in range(5):
            assert login(username=first.username).status_code == 401
        assert_wait(login(username=first.username), 2)
        assert login(username=other.username, password="pass1234").status_code == 200
        assert_wait(login(username=other.username, password="pass1234"), 3600)
        limits.return_value += 3600
        assert login(username=other.username, password="pass1234").status_code == 200

    def test_recovery_starts_a_fresh_private_budget_and_preserves_mfa(self, monkeypatch, limits):
        user = make_user("recover_password")
        WebAuthnCredential.objects.create(user=user, credential_id=b"test", public_key=b"test")
        for _ in range(5):
            assert login(email=user.email).status_code == 401
        assert_wait(login(email=user.email), 2)
        client = APIClient()
        reset = client.post("/api/v1/auth/password-reset/confirm/", {
            "token": password_reset.issue_token(user), "new_password": "Replacement-Password42!",
        }, format="json")
        assert reset.status_code == 200
        assert "openzev_access" not in reset.cookies
        assert_wait(login(email=user.email), 2)
        monkeypatch.setattr(AuthMfaThrottle, "THROTTLE_RATES", {"auth_mfa": "1/hour"})
        for i, fields in enumerate(({"username": user.username}, {"email": user.email})):
            if i:
                assert_wait(login(email=user.email), 2)
                limits.return_value += 2
            challenge = login(**fields, password="Replacement-Password42!")
            assert challenge.data["mfa_required"] and "openzev_access" not in challenge.cookies
            response = client.post(LOGIN + "mfa/", {
                "mfa_token": challenge.data["mfa_token"], "code": "invalid",
            }, format="json", REMOTE_ADDR=f"203.0.113.{i}")
            assert response.status_code == (400 if i == 0 else 429)
        user.refresh_from_db()
        assert user.last_login is None

    @pytest.mark.parametrize("change", ["reassign", "revoke"])
    def test_authentication_must_match_the_reserved_account_and_version(self, change):
        user = make_user("reserved")
        validate = TokenObtainSerializer.validate

        def change_then_validate(serializer, attrs):
            if change == "reassign":
                User.objects.filter(pk=user.pk).update(username="previous")
                User.objects.create_user(username=user.username, email="new@example.org", password="pass1234")
            else:
                User.objects.filter(pk=user.pk).update(session_version=user.session_version + 1)
            return validate(serializer, attrs)

        with patch.object(TokenObtainSerializer, "validate", change_then_validate):
            response = login(email=user.email, password="pass1234")
        assert response.status_code == 401 and response.data["code"] == "invalid_credentials"
        assert "openzev_access" not in response.cookies

    def test_malformed_input_only_uses_network_budget(self):
        user = make_user("malformed")
        for payload in ([1], {}, {"password": "wrong"}, {"email": user.email}, {"email": {}, "password": "x"}):
            response = APIClient().post(LOGIN, payload, format="json")
            assert response.status_code == 400
        assert len(caches["default"]._cache) == 1
        assert login(email=user.email, password="pass1234").status_code == 200

    def test_audit_uses_converted_identifier_and_ignores_nested_data(self):
        make_user("12345")
        assert login(email="  ", username=12345).status_code == 401
        assert login(username={"password": "never-audit"}).status_code == 400
        failures = AuditEvent.objects.filter(action_type="auth.login_failed")
        assert set(failures.values_list("target_display", flat=True)) == {"12345", ""}
        assert not failures.filter(summary__contains="never-audit").exists()

    def test_audit_sanitizes_rejected_text_and_skips_blank_email(self):
        response = APIClient().post(
            LOGIN, rb'{"email":"  ","username":" bad\u0000\ud800 ","password":"wrong"}',
            content_type="application/json",
        )
        assert response.status_code == 400
        event = AuditEvent.objects.get(action_type="auth.login_failed")
        assert event.target_display == "bad??" and "bad??" in event.summary

    @pytest.mark.parametrize("rate", ["0/hour", "-1/hour"])
    def test_nonpositive_network_limits_refuse_requests(self, rate, monkeypatch):
        monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": rate})
        assert_wait(login(username="network"), 3600)
        assert not caches["default"]._cache

    def test_network_budget_uses_the_selected_hop_and_groups_ipv6(self, monkeypatch):
        monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "1/hour"})
        with trusted_proxies(1):
            def through_proxy(address):
                return login(ip="10.0.0.1", forwarded=f"198.51.100.3, {address}", username="network")

            assert through_proxy("2001:db8::1").status_code == 401
            assert_wait(through_proxy("2001:0db8:0:0::2"), 3600)
            assert through_proxy("2001:db8:0:1::1").status_code == 401
            assert through_proxy("192.0.2.1").status_code == 401
            assert_wait(through_proxy("::ffff:192.0.2.1"), 3600)

    def test_unknown_network_shares_a_budget_with_a_fixed_warning(self, monkeypatch, caplog):
        monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "1/hour"})
        with trusted_proxies(1):
            assert login(ip="bad-address", username="one").status_code == 401
            assert_wait(login(ip="other-bad-address", username="two"), 3600)
            assert login(ip="10.0.0.1", forwarded="192.0.2.3", username="three").status_code == 401
        assert login_limits.Event.LOGIN_ADDRESS_UNAVAILABLE in caplog.messages
        assert "bad-address" not in caplog.text

    @pytest.mark.parametrize("scope", ["network", "name", "account"])
    def test_cache_outage_fails_before_password_work(self, scope, caplog):
        user = make_user("unavailable")
        cache = caches["default"]
        original = cache.set

        def fail(key, *args, **kwargs):
            if f":{scope}:" in key:
                raise RedisError("unlogged-example")
            return original(key, *args, **kwargs)

        with patch.object(cache, "set", side_effect=fail), patch.object(User, "check_password") as check:
            response = login(email=user.email, password="pass1234")
        assert response.status_code == 503 and response.data["code"] == "login_unavailable"
        assert "openzev_access" not in response.cookies
        assert "unlogged-example" not in caplog.text
        check.assert_not_called()
        assert login(email=user.email, password="pass1234").status_code == 200

    @pytest.mark.parametrize("url", ["invalid://private", "redis://private/?socket_timeout=invalid"])
    def test_invalid_cache_url_fails_closed_without_logging_the_url(self, settings, url, caplog):
        settings.CACHES = {"default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": url,
        }}
        with patch.object(User, "check_password") as check:
            response = login(username="unavailable")
        assert response.status_code == 503 and response.data["code"] == "login_unavailable"
        check.assert_not_called()
        assert "private" not in caplog.text
        assert any(r.msg == login_limits.Event.LOGIN_LIMIT_UNAVAILABLE and r.exception_class is ValueError
                   for r in caplog.records)

    def test_failed_cleanup_keeps_reservation_without_rejecting_verified_password(self, caplog):
        user = make_user("cleanup")
        with patch.object(caches["default"], "delete", side_effect=OSError):
            assert login(email=user.email, password="pass1234").status_code == 200
        assert caplog.messages.count(login_limits.Event.LOGIN_LIMIT_UNAVAILABLE) == 1
        for _ in range(4):
            assert login(email=user.email).status_code == 401
        assert_wait(login(email=user.email), 2)

    @pytest.mark.parametrize("conflicts", [1, 16])
    def test_valkey_retries_confirmed_conflicts_only_until_the_bound(self, settings, conflicts):
        use_valkey(settings)
        key = "network-test"
        execute = Pipeline.execute
        attempts = 0

        def contend(pipe):
            nonlocal attempts
            attempts += 1
            if attempts <= conflicts:
                # Change the watched key from a separate connection before EXEC.
                caches["default"].set(key, [999], timeout=60)
            return execute(pipe)

        with patch.object(Pipeline, "execute", contend), patch.object(login_limits, "network_key", return_value=key):
            response = login()  # Field validation stops before the name transaction.
        if conflicts == 1:
            assert attempts == 2 and response.status_code == 400
            assert caches["default"].get(key) == [999, 1000]
        else:
            assert attempts == 16 and response.status_code == 503
            assert response.data["code"] == "login_unavailable"
            assert caches["default"].get(key) == [999]

    def test_lost_exec_reply_never_charges_a_second_time(self, settings, monkeypatch):
        use_valkey(settings)
        monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "2/hour"})
        user = make_user("uncertain")
        execute = Pipeline.execute

        def lose_reply(pipe):
            execute(pipe)
            raise WatchError("A ConnectionError occurred while watching one or more keys")

        with patch.object(Pipeline, "execute", lose_reply), patch.object(User, "check_password") as check:
            response = login(email=user.email, password="pass1234")
            assert response.status_code == 503 and response.data["code"] == "login_unavailable"
            check.assert_not_called()
        assert login(email=user.email, password="pass1234").status_code == 200
        assert_wait(login(email=user.email), 3600)

    def test_cache_contains_only_opaque_identities_and_bounded_name_slots(self):
        user = make_user("private_name")
        assert login(email=user.email, password="private_value").status_code == 401
        assert login(username="absent_name").status_code == 401
        cache = caches["default"]._cache
        assert len(cache) == 4
        for value in ("private_name", "private_value", "absent_name", "192.0.2.1", user.password):
            assert value not in repr(cache)
        names = [key for key in cache if ":name:" in key]
        assert len(names) == 2
        assert all(len(key.rsplit(":", 1)[-1]) == 4 for key in names)

    def test_replacing_a_public_slot_does_not_affect_the_private_limit(self, monkeypatch):
        user = make_user("slot")
        digest = login_limits._digest
        monkeypatch.setattr(login_limits, "_digest", lambda name: "aaaa" + digest(name)[4:])
        for _ in range(5):
            assert login(email=user.email).status_code == 401
        assert_wait(login(email=user.email), 2)
        assert login(email="absent@example.com").status_code == 401
        with patch.object(User, "check_password") as check:
            assert login(email=user.email, password="pass1234").status_code == 401
            check.assert_not_called()

    def test_delayed_success_leaves_a_replacement_slot_untouched(self, monkeypatch):
        user = make_user("late_slot")
        digest = login_limits._digest
        monkeypatch.setattr(login_limits, "_digest", lambda name: "aaaa" + digest(name)[4:])
        with login_limits.password_attempt(user, email=user.email, username="") as allowed:
            assert allowed
            for _ in range(5):
                assert login(username="replacement").status_code == 401
        assert_wait(login(username="replacement"), 2)

    def test_delayed_success_preserves_newer_failures(self):
        user = make_user("late")
        with login_limits.password_attempt(user, email=user.email, username="") as allowed:
            assert allowed
            for _ in range(4):
                assert login(email=user.email).status_code == 401
        assert login(email=user.email).status_code == 401
        assert_wait(login(email=user.email), 2)
        with patch.object(User, "check_password") as check:
            assert login(username=user.username, password="pass1234").status_code == 401
            check.assert_not_called()
        assert AuditEvent.objects.filter(
            action_type="auth.login_failed", target_display=user.username, metadata_json__reason="password_throttled",
        ).exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("backend", ["local", "valkey"])
@pytest.mark.parametrize("scope", ["network", "name", "mixed_aliases"])
def test_concurrent_requests_share_admission_slots(settings, monkeypatch, backend, scope):
    if connection.vendor != "postgresql":
        pytest.skip("Concurrent audit writes require PostgreSQL")
    if backend == "valkey":
        use_valkey(settings)
    if scope == "network":
        monkeypatch.setattr(AuthLoginThrottle, "THROTTLE_RATES", {"auth_login": "3/hour"})
    user = make_user("concurrent")
    barrier = Barrier(8)

    def submit(index):
        try:
            barrier.wait(timeout=10)
            if scope == "network":
                return login(username=f"separate-{index}").status_code
            if scope == "mixed_aliases" and index % 2:
                return login(username=user.username, ip=f"192.0.2.{index}").status_code
            return login(email=user.email, ip=f"192.0.2.{index}").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(8)))
    allowed = {"network": 3, "name": 5, "mixed_aliases": 8}[scope]
    assert sorted(results) == [401] * allowed + [429] * (8 - allowed)
    assert AuditEvent.objects.filter(action_type="auth.login_failed").count() == allowed
    private = AuditEvent.objects.filter(metadata_json__reason="password_throttled").count()
    assert private == (3 if scope == "mixed_aliases" else 0)
