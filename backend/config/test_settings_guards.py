"""Guards that keep a DEBUG=False deployment from starting insecure."""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.checks import Error
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError, SystemCheckError
from django.test import SimpleTestCase, TestCase, override_settings

from accounts.checks import production_configuration_configured, production_hosts_configured
from config.settings import validate_signing_keys


@pytest.mark.parametrize("key", [
    "", " " * 64, "short", "change-me-in-production-use-a-long-random-string",
    "django-insecure-" + "1234567890" * 5, "a" * 64, "abcd" * 15 + "a", "abcdefghij" * 6,
    "x" * 38 + "abcde" + "\n", "a " + "1234567890" * 6, "a" * 38 + "bcde",
])
def test_unsafe_signing_keys_are_rejected(key):
    other = secrets.token_hex(32)
    with pytest.raises(ImproperlyConfigured, match="SECRET_KEY"):
        validate_signing_keys(key, other)
    with pytest.raises(ImproperlyConfigured, match="JWT_SIGNING_KEY"):
        validate_signing_keys(other, key)


def _signing_configuration(env_file="", **values):
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    env.update(DEBUG="False", DATABASE_URL="postgres://db/test", FRONTEND_URL="https://zev.example.ch/")
    env.update(values)
    # Read only the test's .env, never the checkout's. Report no secret values.
    probe = """
import importlib, json, os, sys, environ
read_env = environ.Env.read_env
environ.Env.read_env = lambda path: read_env(sys.argv[1]) if sys.argv[1] else None
from config import settings
jwt = settings.SIMPLE_JWT
print(json.dumps({
    "independent": bool(settings.SECRET_KEY) and jwt["SIGNING_KEY"] != settings.SECRET_KEY,
    "django_literal": settings.SECRET_KEY == os.environ.get("SECRET_KEY", settings.SECRET_KEY),
    "jwt_literal": jwt["SIGNING_KEY"] == os.environ.get("JWT_SIGNING_KEY"),
    "stable": jwt["SIGNING_KEY"] == importlib.reload(settings).JWT_SIGNING_KEY,
    "algorithm": jwt["ALGORITHM"], "issuer": jwt["ISSUER"], "audience": jwt["AUDIENCE"],
}))
"""
    return subprocess.run(
        [sys.executable, "-c", probe, env_file], cwd=Path(__file__).resolve().parents[1],
        env=env, capture_output=True, text=True, timeout=15,
    )


@pytest.mark.parametrize("case", ["debug-default", "debug-empty", "debug-configured", "production", "dotenv"])
def test_signing_configuration(case, tmp_path):
    if case == "debug-default":
        result = _signing_configuration(DEBUG="True")
    elif case in ("debug-empty", "debug-configured"):
        jwt_key = secrets.token_urlsafe(50) if case == "debug-configured" else ""
        result = _signing_configuration(DEBUG="True", SECRET_KEY=secrets.token_hex(32), JWT_SIGNING_KEY=jwt_key)
    elif case == "dotenv":
        path = tmp_path / ".env"
        path.write_text(f"SECRET_KEY=${secrets.token_urlsafe(50)}\nJWT_SIGNING_KEY=${secrets.token_hex(32)}\n")
        result = _signing_configuration(path)
    else:
        result = _signing_configuration(SECRET_KEY=secrets.token_hex(32), JWT_SIGNING_KEY=secrets.token_urlsafe(32))
    assert result.returncode == 0, result.stderr
    configured = case not in ("debug-default", "debug-empty")
    assert json.loads(result.stdout) == {
        "independent": True, "django_literal": True, "jwt_literal": configured, "stable": configured,
        "algorithm": "HS256", "issuer": "https://zev.example.ch", "audience": "openzev-api",
    }


@pytest.mark.parametrize("missing", ["SECRET_KEY", "JWT_SIGNING_KEY", "FRONTEND_URL"])
def test_production_requires_signing_settings(missing):
    values = {"SECRET_KEY": secrets.token_hex(32), "JWT_SIGNING_KEY": secrets.token_hex(32)}
    if missing == "FRONTEND_URL":
        values[missing] = "  /"
    else:
        del values[missing]
    result = _signing_configuration(**values)
    assert result.returncode != 0
    assert f"ImproperlyConfigured: Set {missing}" in result.stderr


def test_signing_keys_must_be_independent():
    key = secrets.token_hex(32)
    with pytest.raises(ImproperlyConfigured, match="independently"):
        validate_signing_keys(key, key)


@pytest.mark.parametrize("name", ["SECRET_KEY", "JWT_SIGNING_KEY"])
@pytest.mark.parametrize("source", [
    "authority", "query", "PGPASSWORD", "MFA_ENCRYPTION_KEYS", "INTEGRATION_ENCRYPTION_KEYS", "BACKUP_ENCRYPTION_KEYS",
])
def test_key_reuse_blocks_startup_without_disclosing_values(name, source):
    values = {"SECRET_KEY": secrets.token_urlsafe(50), "JWT_SIGNING_KEY": secrets.token_urlsafe(32)}
    reused = values[name]
    if source == "authority":
        values["DATABASE_URL"] = f"postgres://app:{reused}@db/test"
    elif source == "query":
        values["DATABASE_URL"] = f"postgres://db/test?password={reused}"
    elif source == "PGPASSWORD":
        values[source] = reused
    else:
        values[source] = f"{secrets.token_urlsafe(32)}, {reused}\n"
    result = _signing_configuration(**values)
    assert result.returncode != 0
    label = source if source.endswith("_KEYS") else "the database password"
    assert f"ImproperlyConfigured: {name} matches {label}" in result.stderr
    for key in ("SECRET_KEY", "JWT_SIGNING_KEY"):
        assert values[key] not in result.stdout + result.stderr


@pytest.mark.parametrize("authority", [True, False])
def test_only_the_effective_database_password_is_compared(authority):
    key = secrets.token_urlsafe(32)
    url = f"postgres://app:distinct@db/test?password={key}" if authority else "postgres://db/test?password=distinct"
    result = _signing_configuration(
        SECRET_KEY=key, JWT_SIGNING_KEY=secrets.token_hex(32), DATABASE_URL=url, PGPASSWORD=key,
    )
    assert result.returncode == 0, result.stderr


def test_ambiguous_database_password_fails_without_disclosing_values():
    key = secrets.token_urlsafe(32)
    result = _signing_configuration(
        SECRET_KEY=key, JWT_SIGNING_KEY=secrets.token_hex(32),
        DATABASE_URL=f"postgres://db/test?password=distinct&password={key}",
    )
    assert result.returncode != 0
    assert "Specify only one password" in result.stderr
    assert key not in result.stdout + result.stderr


def _settings_process(expression, *, module="config.settings", debug="0", url="postgres://db/test", **extra):
    # Isolate settings imports from the checkout's .env and earlier tests.
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    env.update(
        DJANGO_SETTINGS_MODULE=module, DEBUG=debug,
        SECRET_KEY=secrets.token_hex(32), JWT_SIGNING_KEY=secrets.token_urlsafe(50),
        **extra,
    )
    if url is not None:
        env["DATABASE_URL"] = url
    return subprocess.run(
        [
            sys.executable, "-c",
            "import environ, json; environ.Env.read_env = lambda *a, **kw: None; "
            f"from django.conf import settings as s; print(json.dumps({expression}))",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env, capture_output=True, text=True, timeout=15,
    )


@pytest.mark.parametrize(
    ("module", "debug", "url", "expected_engine"),
    [
        ("config.settings", "0", None, None),
        ("config.settings", "0", "", None),
        ("config.settings", "0", "sqlite:///:memory:", None),
        ("config.settings", "0", "mysql://db/test", None),
        ("config.settings", "0", "mariadb://db/test", None),
        ("config.settings", "0", "postgis://db/test", None),
        ("config.settings", "0", "postgres://db:bad/test", None),
        ("config.settings", "0", "postgres://db/test", "postgresql"),
        ("config.settings", "0", "postgresql://db/test", "postgresql"),
        ("config.settings", "1", None, "sqlite3"),
        ("config.settings_test", "false", "sqlite:///:memory:", "sqlite3"),
    ],
)
def test_database_configuration_at_startup(module, debug, url, expected_engine):
    result = _settings_process("s.DATABASES['default']['ENGINE']", module=module, debug=debug, url=url)
    if expected_engine is None:
        assert result.returncode != 0
        assert "ImproperlyConfigured: Set DATABASE_URL to a PostgreSQL URL" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == f"django.db.backends.{expected_engine}"


@pytest.mark.parametrize("debug", [False, True])
def test_browser_cookie_defaults_at_startup(debug):
    result = _settings_process(
        "[s.SESSION_COOKIE_NAME, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_NAME, "
        "s.CSRF_COOKIE_SECURE, s.SECURE_HSTS_SECONDS, s.SECURE_HSTS_INCLUDE_SUBDOMAINS, s.SECURE_HSTS_PRELOAD]",
        debug=str(debug),
    )
    assert result.returncode == 0, result.stderr
    prefix = "" if debug else "__Host-"
    assert json.loads(result.stdout) == [
        prefix + "sessionid", not debug, prefix + "csrftoken", not debug, 0 if debug else 31536000, False, False,
    ]


class ProductionHostsCheckTests(SimpleTestCase):
    def test_silent_under_debug(self):
        with override_settings(DEBUG=True):
            self.assertEqual(production_hosts_configured(None), [])

    @override_settings(DEBUG=False, ALLOWED_HOSTS=[], FRONTEND_URL="https://zev.example.ch")
    def test_errors_on_empty_allowed_hosts(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E003")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["localhost"], FRONTEND_URL="https://zev.example.ch")
    def test_errors_on_subset_of_development_hosts(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E003")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["127.0.0.1", "localhost"], FRONTEND_URL="https://zev.example.ch")
    def test_errors_regardless_of_order(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E003")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["*"], FRONTEND_URL="https://zev.example.ch")
    def test_errors_on_wildcard_allowed_hosts(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E003")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["zev.example.ch"], FRONTEND_URL="")
    def test_errors_on_empty_frontend_url(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E004")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["zev.example.ch"], FRONTEND_URL="https://127.0.0.1:8080")
    def test_errors_on_loopback_frontend_url(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E004")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["zev.example.ch"], FRONTEND_URL="http://zev.example.ch")
    def test_errors_on_http_public_frontend_url(self):
        (error,) = production_hosts_configured(None)
        self.assertEqual(error.id, "accounts.E004")

    @override_settings(
        DEBUG=False,
        ALLOWED_HOSTS=["localhost", "127.0.0.1"],
        FRONTEND_URL="http://localhost:5173",
    )
    def test_errors_carry_distinct_ids(self):
        errors = production_hosts_configured(None)
        self.assertTrue(all(isinstance(e, Error) for e in errors))
        self.assertEqual([e.id for e in errors], ["accounts.E003", "accounts.E004"])

    @override_settings(
        DEBUG=False,
        ALLOWED_HOSTS=["zev.example.ch"],
        FRONTEND_URL="https://zev.example.ch",
        CSRF_TRUSTED_ORIGINS=["https://zev.example.ch"],
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.example.ch",
        DEFAULT_FROM_EMAIL="noreply@zev.example.ch",
        WEBAUTHN_RP_ID="zev.example.ch",
        WEBAUTHN_ORIGIN="https://zev.example.ch",
        MFA_ENCRYPTION_KEYS=["dummy"],
    )
    def test_check_command_passes_when_configured(self):
        call_command("check")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["localhost"], FRONTEND_URL="http://localhost:5173")
    def test_check_command_raises_for_localhost_in_prod(self):
        with self.assertRaises(SystemCheckError):
            call_command("check")


class ProductionConfigurationCheckTests(SimpleTestCase):
    @override_settings(DEBUG=True)
    def test_silent_under_debug(self):
        from accounts.checks import production_configuration_configured

        self.assertEqual(production_configuration_configured(None), [])

    @override_settings(DEBUG=False, CSRF_TRUSTED_ORIGINS=[])
    def test_errors_on_empty_csrf_origins(self):
        errors = production_configuration_configured(None)
        self.assertIn("accounts.E005", [error.id for error in errors])

    @override_settings(DEBUG=False, CSRF_TRUSTED_ORIGINS=["http://zev.example.ch"])
    def test_errors_on_insecure_csrf_origin(self):
        errors = production_configuration_configured(None)
        self.assertIn("accounts.E005", [error.id for error in errors])

    @override_settings(DEBUG=False, FRONTEND_URL="https://zev.example.ch")
    def test_warns_on_mismatched_frontend_csrf_origin_without_changing_trust(self):
        for origin in ("https://zev.example.ch/", " https://zev.example.ch", "https://other.example.ch"):
            with self.subTest(origin=origin), override_settings(CSRF_TRUSTED_ORIGINS=[origin]):
                issues = production_configuration_configured(None)
                self.assertIn("accounts.W003", [issue.id for issue in issues])
        for origin in ("https://zev.example.ch", "https://*.example.ch"):
            with self.subTest(origin=origin), override_settings(
                FRONTEND_URL="https://ZEV.Example.ch:443/", CSRF_TRUSTED_ORIGINS=[origin],
            ):
                issues = production_configuration_configured(None)
                self.assertNotIn("accounts.W003", [issue.id for issue in issues])

    @override_settings(DEBUG=False, EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_errors_on_console_email_backend(self):
        errors = production_configuration_configured(None)
        self.assertIn("accounts.E006", [error.id for error in errors])

    @override_settings(
        DEBUG=False,
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="",
        DEFAULT_FROM_EMAIL="",
    )
    def test_errors_on_incomplete_smtp_email(self):
        errors = production_configuration_configured(None)
        self.assertIn("accounts.E007", [error.id for error in errors])

    @override_settings(DEBUG=False, WEBAUTHN_RP_ID="", WEBAUTHN_ORIGIN="")
    def test_errors_on_empty_webauthn_settings(self):
        errors = production_configuration_configured(None)
        ids = [error.id for error in errors]
        self.assertIn("accounts.E008", ids)
        self.assertIn("accounts.E009", ids)


class SeedDemoGuardTests(TestCase):    # TestCase, not SimpleTestCase: @transaction.atomic on handle() opens a DB
    # transaction before the DEBUG guard raises.
    @override_settings(DEBUG=False)
    def test_seed_demo_refuses_in_production(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo")


def _proxy_header_in_subprocess(num_proxies, cidrs=""):
    result = _settings_process(
        "[s.SECURE_PROXY_SSL_HEADER, s.REST_FRAMEWORK['NUM_PROXIES']]",
        debug="1", url=None, NUM_PROXIES=num_proxies, TRUSTED_PROXY_CIDRS=cidrs,
    )
    result.check_returncode()
    return json.loads(result.stdout)


class ProxySettingsTests(SimpleTestCase):
    def test_forwarded_proto_is_not_trusted_without_configured_proxy(self):
        self.assertEqual(_proxy_header_in_subprocess("0"), [None, 0])

    def test_forwarded_proto_is_trusted_when_configured(self):
        self.assertEqual(
            _proxy_header_in_subprocess("1", "10.0.0.1"),
            [["openzev.forwarded_proto", "https"], 0],
        )

    def test_positive_count_requires_explicit_trust(self):
        with self.assertRaises(subprocess.CalledProcessError) as error:
            _proxy_header_in_subprocess("1")
        self.assertIn("TRUSTED_PROXY_CIDRS", error.exception.stderr)
