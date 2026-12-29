"""Guards that keep a DEBUG=False deployment from starting insecure."""

import json
import os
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
from config.settings import _INSECURE_SECRET_KEY, validate_secret_key


class ValidateSecretKeyTests(SimpleTestCase):
    def test_rejects_placeholder_in_production(self):
        with self.assertRaises(ImproperlyConfigured):
            validate_secret_key(False, _INSECURE_SECRET_KEY)

    def test_rejects_empty_key_in_production(self):
        with self.assertRaises(ImproperlyConfigured):
            validate_secret_key(False, "")

    def test_accepts_real_key_in_production(self):
        validate_secret_key(False, "a-long-random-secret-key-for-production-use")

    def test_silent_in_debug(self):
        validate_secret_key(True, _INSECURE_SECRET_KEY)
        validate_secret_key(True, "")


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
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    env.update(DJANGO_SETTINGS_MODULE=module, DEBUG=debug, SECRET_KEY="test-settings-guard-key")
    if url is not None:
        env["DATABASE_URL"] = url

    # Ignore the checkout's .env, including when testing an absent URL.
    result = subprocess.run(
        [
            sys.executable, "-c",
            "import environ; environ.Env.read_env = lambda *a, **kw: None; "
            "from django.conf import settings; print(settings.DATABASES['default']['ENGINE'])",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env, capture_output=True, text=True, timeout=15,
    )
    if expected_engine is None:
        assert result.returncode != 0
        assert "ImproperlyConfigured: Set DATABASE_URL to a PostgreSQL URL" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == f"django.db.backends.{expected_engine}"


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
    """Import settings in an isolated interpreter (in-process reload leaks
    attributes between cases depending on test order)."""
    env = os.environ.copy()
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "DEBUG": "True",
            "SECRET_KEY": "test-settings-guard-key",
            "NUM_PROXIES": num_proxies,
            "TRUSTED_PROXY_CIDRS": cidrs,
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json, django; django.setup(); "
            "from django.conf import settings; "
            "print(json.dumps([settings.SECURE_PROXY_SSL_HEADER, settings.REST_FRAMEWORK['NUM_PROXIES']]))",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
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
