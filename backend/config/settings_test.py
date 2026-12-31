"""Test-only settings.

Imports the production configuration with faster password hashing, isolated
caches and pre-cutover defaults for legacy authentication fixtures. Tests for
enforced privileged access override the deadline explicitly.
"""
from cryptography.fernet import Fernet

from .settings import *  # noqa: F401,F403

# Existing endpoint fixtures sign in with only a password. Exercise those
# contracts before cutover. The enforcement suite overrides this with None.
PRIVILEGED_MFA_ENFORCE_AT = privileged_mfa_cutover("9999-01-01T00:00:00+00:00")  # noqa: F405

# The default PBKDF2 hasher runs ~600k iterations per password; the suite creates
# well over a hundred users, so hashing dominates the run time. Tests don't need
# real password security — MD5 cuts the full suite from minutes to well under one.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Every participant read touches the geocoding cache (ParticipantSerializer's
# building_footprint field). Tests shouldn't need a real Valkey/Redis instance for that —
# an in-memory cache behaves the same for anything under test.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# Throttle counters live in that cache and survive between tests, so a suite
# that reuses one API key would start failing once it crossed the hourly limit —
# in whichever test happened to be the 601st. Tests that exercise throttling
# override the rate themselves.
# Derived from the real scopes rather than restated, so a throttle added to
# settings.py cannot be missed here — the failure that produces is a wall of
# ImproperlyConfigured in unrelated tests, which says nothing about the cause.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        scope: None
        for scope in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]  # noqa: F405
    },
}

# As with DRF rates, password-limit tests restore the production schedule.
LOGIN_FAILURE_DELAYS = ()

# Pin the env-tunable upload caps to their defaults so a developer's local
# .env cannot change what the suite observes; limit tests patch the module
# constants directly.
IMPORT_MAX_ROWS = 200_000
INBOX_MAX_UPLOAD_BYTES = 10 * 1024 * 1024
INBOX_CLAMD_SOCKET = ""
TRANSFER_MAX_DECOMPRESSED_MB = 500

# Run Celery tasks inline: the suite has no broker, and a task that is queued
# but never run is a notification the tests could not observe.
CELERY_TASK_ALWAYS_EAGER = True
JOB_FAILURE_ALERT_EMAIL = ""

# Only this test process can open its synthetic OAuth and link credentials.
CREDENTIAL_ENCRYPTION_KEYS = [Fernet.generate_key().decode()]

# Backup settings come from the environment; pin them so a developer's local
# .env cannot change what the suite observes. Tests that need a key or S3
# credentials override them explicitly.
BACKUP_ENCRYPTION_KEYS = []
BACKUP_REQUIRE_ENCRYPTION = False
BACKUP_S3_ACCESS_KEY_ID = ""
BACKUP_S3_SECRET_ACCESS_KEY = ""
BACKUP_WORK_DIR = ""
BACKUP_SAFETY_RETENTION_DAYS = 30
PRIVACY_AUDIT_NETWORK_RETENTION_DAYS = 365
PRIVACY_EMAIL_LOG_RETENTION_DAYS = 730
PRIVACY_BANK_PAYER_RETENTION_DAYS = 730
PRIVACY_TOKEN_GRACE_DAYS = 30
PRIVACY_NOTIFICATION_READ_RETENTION_DAYS = 30
PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS = 180
