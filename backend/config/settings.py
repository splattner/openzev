"""
openZEV Django settings.
Production Compose mounts database passwords separately from the environment.
"""
import os
import secrets
from datetime import datetime
from pathlib import Path
import environ
from celery.schedules import crontab
from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

from config.client_ip import trusted_proxy_networks
from config.logging import logging_config

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
)
environ.Env.read_env(BASE_DIR / ".env")

DEBUG = env("DEBUG")
# Read literal keys after read_env. django-environ interprets a leading $
# (possible in a Django-generated key) as an environment variable reference.
SECRET_KEY = os.environ.get("SECRET_KEY", "")
JWT_SIGNING_KEY = os.environ.get("JWT_SIGNING_KEY", "")
if DEBUG:
    SECRET_KEY = SECRET_KEY or "change-me-in-production-use-a-long-random-string"
    # Local sessions last until restart unless a shared development key is configured.
    JWT_SIGNING_KEY = JWT_SIGNING_KEY or secrets.token_urlsafe(50)


def validate_signing_keys(secret_key: str, jwt_key: str) -> None:
    """Catch common configuration mistakes. Only the generator can ensure randomness."""
    for name, key in (("SECRET_KEY", secret_key), ("JWT_SIGNING_KEY", jwt_key)):
        # 32 random bytes fit in 43 unpadded base64 characters. Keep hex
        # and Django-generated keys usable too, regardless of character classes.
        if (
            len(key) < 43
            or len(set(key)) < 5
            or not key.isprintable()
            or any(c.isspace() for c in key)
            or key.lower().startswith(("change-me", "django-insecure-"))
            or key in (key + key)[1:-1]  # an exact repetition of a shorter string
        ):
            raise ImproperlyConfigured(
                f"Set {name} to an independently generated production key "
                "(at least 43 characters without whitespace, e.g. secrets.token_urlsafe(50))."
            )
    if secret_key == jwt_key:
        raise ImproperlyConfigured("Generate JWT_SIGNING_KEY independently of SECRET_KEY.")


if not DEBUG:
    validate_signing_keys(SECRET_KEY, JWT_SIGNING_KEY)

ADMIN_ENABLED = env.bool("DJANGO_ADMIN_ENABLED", default=DEBUG)
# Potentially unsafe in production: Swagger UI and ReDoc run the latest scripts from
# a public CDN on the app's origin, where they could act as whoever is signed in.
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=DEBUG)
# OAuth token/userinfo endpoints must resolve to public addresses unless an operator opts in (e.g. an in-cluster Keycloak).
OAUTH_ALLOW_PRIVATE_HOSTS = env.bool("OAUTH_ALLOW_PRIVATE_HOSTS", default=DEBUG)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

LOGGING = logging_config(
    debug=DEBUG,
    level=env("LOG_LEVEL", default="INFO"),
    output=env("LOG_FORMAT", default=None),
)

# Each private listener validates its own address.
METRICS_ENABLED = env("METRICS_ENABLED", default="false").lower() in {"1", "true", "yes", "on"}
METRICS_PORT = env("METRICS_PORT", default="9100")
METRICS_PATH = env("METRICS_PATH", default="/metrics")

# ── Applications ─────────────────────────────────────────────────────────────
INSTALLED_APPS = [
    "config.apps.StaffAdminConfig",
    # Resolve openZEV's session-revoking changepassword before Django's.
    "accounts",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "drf_spectacular",
    "django_celery_beat",
    # openZEV apps
    "zev",
    "tariffs",
    "metering",
    "invoices",
    "audit",
    "feasibility",
    "allocation",
    "exports",
    "backups",
    "privacy",
    "mcp_server",
    "analytics",
    "notifications",
    "inbox",
]

MIDDLEWARE = [
    # Outermost so short-circuit responses, redirects and errors are covered too.
    "config.http.private_response_cache",
    "config.client_ip.TrustedProxyMiddleware",
    "audit.middleware.AuditRequestContextMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "accounts.cookies.browser_cookie_middleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    # Issues the CSRF cookie and protects Django admin. DRF views check CSRF explicitly.
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.privileged_mfa.AdminMfaBoundary",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# ── Proxy and browser transport hardening ─────────────────────────────────────
# Only TrustedProxyMiddleware can set this non-HTTP key after checking every hop.
NUM_PROXIES = env.int("NUM_PROXIES", default=0)
if NUM_PROXIES < 0:
    raise ImproperlyConfigured("NUM_PROXIES must be >= 0.")
TRUSTED_PROXY_CIDRS = trusted_proxy_networks(env("TRUSTED_PROXY_CIDRS", default=""), NUM_PROXIES)
if NUM_PROXIES > 0:
    SECURE_PROXY_SSL_HEADER = ("openzev.forwarded_proto", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=not DEBUG)
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0 if DEBUG else 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False)
SECURE_HSTS_PRELOAD = False
SECURE_CSP = {"frame-ancestors": [CSP.NONE], "base-uri": [CSP.NONE], "object-src": [CSP.NONE]}
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_NAME = "sessionid" if DEBUG else "__Host-sessionid"
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_NAME = "csrftoken" if DEBUG else "__Host-csrftoken"
CSRF_COOKIE_SAMESITE = "Lax"

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
    {
        # Validation-only engine for the admin PDF-template editor: unknown
        # template variables render as a sentinel (instead of Django's default
        # silent empty string) so PATCH can reject typo'd variables. Loaders
        # mirror the default engine so {% include %} resolves identically.
        "NAME": "strict-validation",
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "string_if_invalid": "__INVALID_TPL_VAR__:%s",
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ── Database ──────────────────────────────────────────────────────────────────
import dj_database_url

_require_postgres = not DEBUG and env("DJANGO_SETTINGS_MODULE", default="") != "config.settings_test"
_database_error = "Set DATABASE_URL to a PostgreSQL URL when DEBUG=False."

try:
    _database = dj_database_url.config(
        default=f"sqlite:///{BASE_DIR}/db.sqlite3",
        # A threaded dev server needs 0 to avoid accumulating connections.
        conn_max_age=env.int("DB_CONN_MAX_AGE", default=600),
    )
except (dj_database_url.UnknownSchemeError, dj_database_url.ParseError):
    if _require_postgres:
        raise ImproperlyConfigured(_database_error) from None
    raise

if _require_postgres and _database.get("ENGINE") != "django.db.backends.postgresql":
    raise ImproperlyConfigured(_database_error)

OPENZEV_COMPOSE_DB = env.bool("OPENZEV_COMPOSE_DB", default=False)
if OPENZEV_COMPOSE_DB:
    import compose_postgres

    if (
        _database.get("ENGINE") != "django.db.backends.postgresql"
        or _database.get("USER") not in compose_postgres.ROLES
        or _database.get("PASSWORD")
        or _database.get("OPTIONS", {}).get("password")
    ):
        raise ImproperlyConfigured("Expected a Compose PostgreSQL role and no password in DATABASE_URL.")
    try:
        _database["PASSWORD"] = compose_postgres.password(_database["USER"])
    except ValueError as error:
        raise ImproperlyConfigured(str(error)) from None
    _database.setdefault("OPTIONS", {})["require_auth"] = "scram-sha-256"

DATABASES = {"default": _database}

# ── Custom user model ─────────────────────────────────────────────────────────
AUTH_USER_MODEL = "accounts.User"

# ── Password validation ───────────────────────────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "accounts.initial_password.InitialPasswordValidator"},
    {"NAME": "accounts.password_policy.PasswordPolicyValidator"},
]

# ── Internationalisation ──────────────────────────────────────────────────────
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Europe/Zurich"
USE_I18N = True
USE_TZ = True

# ── Static & media files ──────────────────────────────────────────────────────
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", default=str(BASE_DIR / "media")))

# Release version, recorded in backup manifests for humans. Purely
# informational: compatibility is decided by the recorded migration state, not
# by this string, so leaving it unset is fine.
OPENZEV_VERSION = env("OPENZEV_VERSION", default="")

# Named in transfer-archive manifests so an imported archive says which
# instance it came from. Empty on a single-instance deployment.
INSTANCE_NAME = env("INSTANCE_NAME", default="")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ── Django REST Framework ─────────────────────────────────────────────────────
REST_FRAMEWORK = {
    # TrustedProxyMiddleware has already normalized REMOTE_ADDR.
    "NUM_PROXIES": 0,
    "EXCEPTION_HANDLER": "config.api_errors.api_exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.CookieJWTAuthentication",
        "accounts.authentication.ApiKeyAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "accounts.throttling.ApiKeyRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        # Only applies to key-authenticated requests; cookie sessions return a
        # null cache key for this scope; endpoint-specific user budgets still apply.
        "api_key": env("API_KEY_THROTTLE_RATE", default="600/hour"),
        "audit_list": env("AUDIT_LIST_THROTTLE_RATE", default="60/minute"),
        # Per-IP budgets for the public auth endpoints (accounts.throttling).
        # Per push token (supplementary energy data); a 15-minute feed needs 4/hour.
        "supplementary_push": env("SUPPLEMENTARY_PUSH_THROTTLE_RATE", default="120/hour"),
        # Per push token for live samples: one per 4 s on average, on top of LIVE_MIN_PUSH_INTERVAL_S.
        "live_push": env("LIVE_PUSH_THROTTLE_RATE", default="900/hour"),
        # Per user or API key on the live read endpoints: one request every 5 s.
        "live_read": env("LIVE_READ_THROTTLE_RATE", default="720/hour"),
        "price_feed": env("PRICE_FEED_THROTTLE_RATE", default="240/hour"),
        # Per analytics token; a Grafana dashboard refreshing a handful of panels every 30 s needs ~600/hour.
        "analytics_token": env("ANALYTICS_TOKEN_THROTTLE_RATE", default="1200/hour"),
        "session_inspect": "20/hour",
        "session_revoke": "20/hour",
        "auth_login": env("AUTH_LOGIN_THROTTLE_RATE", default="40/hour"),
        "auth_refresh": env("AUTH_REFRESH_THROTTLE_RATE", default="60/hour"),
        "auth_register": env("AUTH_REGISTER_THROTTLE_RATE", default="10/hour"),
        "auth_verify": env("AUTH_VERIFY_THROTTLE_RATE", default="30/hour"),
        "auth_password_reset": env("AUTH_PASSWORD_RESET_THROTTLE_RATE", default="10/hour"),
        "auth_oauth_initiate": env("AUTH_OAUTH_INITIATE_THROTTLE_RATE", default="60/hour"),
        "auth_oauth_exchange": env("AUTH_OAUTH_EXCHANGE_THROTTLE_RATE", default="40/hour"),
        # Per-ACCOUNT (not per-IP) budget on the MFA challenge exchange —
        # see accounts.throttling.AuthMfaThrottle.
        "auth_mfa": env("AUTH_MFA_THROTTLE_RATE", default="10/hour"),
        "mfa_setup": env("MFA_SETUP_THROTTLE_RATE", default="10/hour"),
        # Shared by credential confirmation and the current-password check.
        "auth_reauth": env("AUTH_REAUTH_THROTTLE_RATE", default="20/hour"),
        # Per-account budget on requesting an email-address change (checks the password).
        "auth_email_change": env("AUTH_EMAIL_CHANGE_THROTTLE_RATE", default="5/hour"),
        # Per-IP budget on the passkey authentication ceremony (begin and
        # complete both count) — bounds assertion-verification cost.
        "auth_passkey": env("AUTH_PASSKEY_THROTTLE_RATE", default="30/hour"),
        # Per-IP budget for the unauthenticated invoice-link endpoints. A
        # household refreshing its own bill costs a handful; a scanner walking
        # prefixes runs out long before entropy would have saved it anyway.
        "invoice_link": env("INVOICE_LINK_THROTTLE_RATE", default="60/hour"),
        # Per invoice link, so one leaked invoice cannot be used to bombard a
        # participant's mailbox regardless of where the requests originate.
        "magic_link_request": env("MAGIC_LINK_THROTTLE_RATE", default="5/hour"),
        # Per-IP budget for the unauthenticated onboarding-consume endpoint.
        "onboarding_link": env("ONBOARDING_LINK_THROTTLE_RATE", default="60/hour"),
        # Per-user budgets bounding bulk uploads (worker-exhaustion guard).
        "import": env("IMPORT_THROTTLE_RATE", default="600/hour"),
        "inbox_upload": env("INBOX_UPLOAD_THROTTLE_RATE", default="6/minute"),
        "transfer_import": env("TRANSFER_IMPORT_THROTTLE_RATE", default="20/hour"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

# Seconds after each failed password check within 15 minutes. Saturates at 30s.
LOGIN_FAILURE_DELAYS = (0, 0, 0, 0, 2, 4, 8, 16, 30)

# ── Upload hardening volume caps ──────────────────────────────────────────────
# Rationale: docs/specs/2026-03-metering-import-and-quality.md §4.4.
IMPORT_MAX_ROWS = env.int("IMPORT_MAX_ROWS", default=200_000)
TRANSFER_MAX_DECOMPRESSED_MB = env.int("TRANSFER_MAX_DECOMPRESSED_MB", default=500)
# One operator document uploaded to the participant inbox (SPEC-2026-11-participant-document-inbox §5.2).
INBOX_MAX_UPLOAD_BYTES = env.int("INBOX_MAX_UPLOAD_BYTES", default=10 * 1024 * 1024)
INBOX_CLAMD_SOCKET = env("INBOX_CLAMD_SOCKET", default="")

from datetime import timedelta

FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")
_jwt_issuer = FRONTEND_URL.strip().rstrip("/")
if not DEBUG and not _jwt_issuer:
    raise ImproperlyConfigured("Set FRONTEND_URL to the public HTTPS origin for the JWT issuer.")

BROWSER_SESSION_IDLE = timedelta(minutes=30)
BROWSER_SESSION_ABSOLUTE = timedelta(hours=12)

SIMPLE_JWT = {
    "ALGORITHM": "HS256",
    "SIGNING_KEY": JWT_SIGNING_KEY,
    "ISSUER": _jwt_issuer,
    "AUDIENCE": "openzev-api",
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=12),
    "ROTATE_REFRESH_TOKENS": True,
}

# ── API keys ──────────────────────────────────────────────────────────────────
# Applied when a key is created without an explicit expiry. Set to 0 for keys
# that never expire by default (not recommended).
API_KEY_DEFAULT_EXPIRY_DAYS = env.int("API_KEY_DEFAULT_EXPIRY_DAYS", default=365)
# How stale ``last_used_at`` may be before it is rewritten. Bounds the write
# amplification of key authentication; see accounts.api_keys.touch_last_used.
API_KEY_LAST_USED_RESOLUTION = timedelta(
    minutes=env.int("API_KEY_LAST_USED_RESOLUTION_MINUTES", default=5)
)

# Analytics computes allocations per request. Limit the readings scanned
# independently of the number of rows returned (SPEC-2026-analytics-dataset-api).
ANALYTICS_MAX_READINGS = env.int("ANALYTICS_MAX_READINGS", default=300_000)
# Output rows per request (JSON or CSV).
ANALYTICS_MAX_ROWS = env.int("ANALYTICS_MAX_ROWS", default=200_000)
# A participant sees ZEV-wide totals only when at least this many participants
# shared the ZEV on every day of the range: with fewer, "ZEV total minus me" is
# another person's load profile.
ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE = env.int(
    "ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE", default=5
)

# ── Two-factor authentication (MFA) ────────────────────────────────────────────
# Fernet keys for the TOTP secret at rest (accounts.mfa_crypto). Deliberately
# independent of SECRET_KEY — see ADR 0021 — because SECRET_KEY is designed to
# be rotated and a TOTP secret is durable state with no other copy on the
# server. The FIRST key encrypts; every key is tried on decrypt, so a rotation
# is: prepend the new key, run `manage.py rotate_mfa_key`, then drop the old
# key. Generate one with:
#     python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Empty by default: TOTP enrolment is refused (503) until this is set, rather
# than falling back to a weaker guarantee. See accounts.checks.mfa_key_configured.
MFA_ENCRYPTION_KEYS = env.list("MFA_ENCRYPTION_KEYS", default=[])


def privileged_mfa_cutover(value):
    """A fixed instant, never a sliding grace period on each restart."""
    if not value:
        return None
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is not None:
            return instant
    except ValueError:
        pass
    raise ImproperlyConfigured("PRIVILEGED_MFA_ENFORCE_AT must be an ISO 8601 timestamp with a UTC offset.")


PRIVILEGED_MFA_ENFORCE_AT = privileged_mfa_cutover(env("PRIVILEGED_MFA_ENFORCE_AT", default=""))


# OAuth clients and reusable participant links. Keep the same independent
# newest-first keyring on the backend and worker (ADR 0066).
def credential_encryption_keys() -> list[str]:
    # env.list drops empty slots, silently promoting a fallback to primary.
    raw = env("CREDENTIAL_ENCRYPTION_KEYS", default="")
    return [entry.strip() for entry in raw.split(",")] if raw.strip() else []


CREDENTIAL_ENCRYPTION_KEYS = credential_encryption_keys()

# Fernet keys for third-party integration credentials at rest
# (metering.supplementary.crypto, ADR 0031): the participant's Solar Manager API
# key. Independent of SECRET_KEY, MFA_ENCRYPTION_KEYS and BACKUP_ENCRYPTION_KEYS.
# The FIRST key encrypts; every key is tried on decrypt. Rotation: prepend the
# new key, run `manage.py rotate_integration_key`, then drop the old one.
# Empty by default: pull sources cannot be connected (503) until it is set; the
# push endpoint and file import store no reversible secret and keep working.
INTEGRATION_ENCRYPTION_KEYS = env.list("INTEGRATION_ENCRYPTION_KEYS", default=[])

# Supplementary energy data (SPEC-2026-supplementary-energy-data).
SUPPLEMENTARY_SYNC_INTERVAL_S = env.int("SUPPLEMENTARY_SYNC_INTERVAL_S", default=3600)
# A live sample older than this counts as missing (SPEC-2026-live-energy-data §4.5).
LIVE_MAX_AGE_S = env.int("LIVE_MAX_AGE_S", default=60)
# A second push within this window answers 429: a feed every 5 to 10 s is plenty.
LIVE_MIN_PUSH_INTERVAL_S = env.int("LIVE_MIN_PUSH_INTERVAL_S", default=5)
# Today's curve: mean of the samples per bucket, kept this long. Cache only (ADR 0044).
LIVE_CURVE_BUCKET_S = env.int("LIVE_CURVE_BUCKET_S", default=300)
LIVE_CURVE_RETENTION_H = env.int("LIVE_CURVE_RETENTION_H", default=48)
# ``live_last_seen_at`` is written at most this often. Keep it well below LIVE_MAX_AGE_S, or a
# source pushing every 10 s shows as stale between two writes.
LIVE_LAST_SEEN_RESOLUTION_S = env.int("LIVE_LAST_SEEN_RESOLUTION_S", default=30)
# Plausibility cap for any pushed or pulled value (5 MW).
LIVE_MAX_ABS_POWER_W = env.int("LIVE_MAX_ABS_POWER_W", default=5_000_000)
# Pull sources (Solar Manager) are polled only while somebody has the live view open: a snapshot or
# curve request marks the ZEV as watched for this long (SPEC-2026-live-energy-data §4.5, §6.2).
LIVE_WATCH_TTL_S = env.int("LIVE_WATCH_TTL_S", default=120)
# Beat period of poll_live_sources, and the pace of a pulled source. Keep it below LIVE_MAX_AGE_S,
# or a value is already stale when the next one arrives (metering.W003 warns).
LIVE_PULL_INTERVAL_S = env.int("LIVE_PULL_INTERVAL_S", default=30)
# Production forecast (SPEC-2026-live-energy-data §4.5, §6.3). The horizon is a cap: forecast.solar's public
# tier reaches today and tomorrow, Solar Manager three days.
FORECAST_REFRESH_INTERVAL_S = env.int("FORECAST_REFRESH_INTERVAL_S", default=3600)
FORECAST_HORIZON_H = env.int("FORECAST_HORIZON_H", default=72)
FORECAST_SOLAR_BASE_URL = env("FORECAST_SOLAR_BASE_URL", default="https://api.forecast.solar")
FORECAST_SOLAR_API_KEY = env("FORECAST_SOLAR_API_KEY", default="")
# The public tier allows 12 calls per hour per calling IP and one plane per call, so a plant with n planes
# costs n calls. Stay below that; a source that does not fit waits for the next tick.
FORECAST_SOLAR_MAX_CALLS_PER_HOUR = env.int("FORECAST_SOLAR_MAX_CALLS_PER_HOUR", default=10)
# A forecast.solar source is refreshed at most this often: forecasts move slowly and every plane is a call.
FORECAST_SOLAR_MIN_REFRESH_S = env.int("FORECAST_SOLAR_MIN_REFRESH_S", default=10800)
PV_PLANES_MAX_PER_METERING_POINT = env.int("PV_PLANES_MAX_PER_METERING_POINT", default=4)
# A rate is shown only when at least this share of the expected 15-minute
# intervals carries data; below it the rate is withheld rather than misleading.
SUPPLEMENTARY_MIN_COVERAGE = env.float("SUPPLEMENTARY_MIN_COVERAGE", default=0.95)
SUPPLEMENTARY_BACKFILL_MAX_DAYS = env.int("SUPPLEMENTARY_BACKFILL_MAX_DAYS", default=400)
SUPPLEMENTARY_RECONCILE_TOLERANCE = env.float("SUPPLEMENTARY_RECONCILE_TOLERANCE", default=0.10)
# Rows accepted per push request (about 20 days at 15 minutes) and per CSV upload.
SUPPLEMENTARY_INGEST_MAX_ROWS = env.int("SUPPLEMENTARY_INGEST_MAX_ROWS", default=2000)
SUPPLEMENTARY_CSV_MAX_ROWS = env.int("SUPPLEMENTARY_CSV_MAX_ROWS", default=50_000)
# Overridable only so tests can point at a stub; the client contacts no other host.
SOLAR_MANAGER_BASE_URL = env("SOLAR_MANAGER_BASE_URL", default="https://cloud.solar-manager.ch")

# WebAuthn relying-party identity. RP_ID must be the domain the browser sees
# (e.g. "zev.example.ch") and ORIGIN the full origin the SPA is served from;
# a mismatch makes every passkey ceremony fail with an opaque browser error,
# which accounts.checks.webauthn_rp_configured warns about outside DEBUG.
WEBAUTHN_RP_ID = env("WEBAUTHN_RP_ID", default="localhost")
WEBAUTHN_RP_NAME = env("WEBAUTHN_RP_NAME", default="openZEV")
WEBAUTHN_ORIGIN = env("WEBAUTHN_ORIGIN", default="http://localhost:5173")

# ── CORS ──────────────────────────────────────────────────────────────────────
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=["http://localhost:5173", "http://localhost:3000"],
)
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = (*default_headers, "content-range", "x-chunk-sha256", "x-openzev-session", "x-reauth-token")
CORS_EXPOSE_HEADERS = ("x-openzev-session", "x-openzev-session-ended")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=CORS_ALLOWED_ORIGINS)

# ── DRF Spectacular (OpenAPI) ─────────────────────────────────────────────────
SPECTACULAR_SETTINGS = {
    "TITLE": "openZEV API",
    "DESCRIPTION": "REST API for the openZEV (v)ZEV billing platform",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {"InvoiceStatus": "invoices.models.InvoiceStatus"},
}

# ── Email ─────────────────────────────────────────────────────────────────────
EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=25)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
# Seconds before a stalled SMTP connection is abandoned. Without it (Django's
# default is no timeout) one unresponsive mail server can hold a request open
# indefinitely — several auth flows send mail while the person waits.
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=20)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="openzev@example.com")
JOB_FAILURE_ALERT_EMAIL = env("JOB_FAILURE_ALERT_EMAIL", default="").strip(" \t")

# ── Cache ─────────────────────────────────────────────────────────────────────
# Valkey (Redis-compatible, hence the redis:// scheme and Django's Redis backend).
# Separate logical DB from the Celery broker (db 0) so cache keys never
# collide with Celery's own bookkeeping keys.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("CACHE_URL", default="redis://localhost:6379/1"),
    }
}

# ── Celery ────────────────────────────────────────────────────────────────────
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULER = "config.scheduler:MonitoredDatabaseScheduler"
# Operator-owned endpoint references. Secret material stays in worker-mounted files.
SDAT_TRANSPORTS = env.json("SDAT_TRANSPORTS", default={})
CELERY_BEAT_SCHEDULE = {
    "sweep-sdat-intakes": {"task": "metering.tasks.sweep_sdat_intakes", "schedule": 60.0},
    "check-metering-coverage": {
        "task": "notifications.tasks.check_metering_coverage",
        "schedule": crontab(hour=8, minute=0),
    },
    "cleanup-expired-oauth-tokens": {
        "task": "accounts.tasks.cleanup_expired_oauth_tokens",
        "schedule": 300.0,
    },
    "cleanup-expired-export-jobs": {
        "task": "exports.tasks.sweep_export_jobs",
        "schedule": 3600.0,
    },
    # Invoice PDFs, emails and batches whose worker was killed.
    "sweep-interrupted-invoice-jobs": {
        "task": "invoices.tasks.sweep_interrupted_invoice_jobs",
        "schedule": 600.0,
    },
    # Every four hours, not daily: endpoints may publish day-ahead prices or
    # republish the current day at different times, so there is no one moment
    # at which a day's prices are final. Re-fetching a window
    # already stored is an idempotent upsert, so extra ticks cost only a
    # request.
    # Retention, expiry and stalled-job recovery for backups. Also runs at the
    # start of every backup, so a deployment without beat still cleans up.
    "sweep-backup-artifacts": {
        "task": "backups.tasks.sweep_backup_artifacts",
        "schedule": 3600.0,
    },
    # Retention for personal data nothing else expires: audit IPs, email
    # recipients, spent one-time tokens (PRIVACY_* settings below).
    "sweep-personal-data": {
        "task": "privacy.tasks.sweep_personal_data",
        "schedule": 24 * 60 * 60.0,
    },
    "refresh-dynamic-tariff-sources": {
        "task": "tariffs.tasks.refresh_dynamic_tariff_sources",
        "schedule": 4 * 60 * 60.0,
    },
    # Pull sources (Solar Manager) for the participant's own gross energy data.
    "refresh-supplementary-sources": {
        "task": "metering.tasks.refresh_supplementary_sources",
        "schedule": float(SUPPLEMENTARY_SYNC_INTERVAL_S),
    },
    # Demand-driven: only ZEVs with the live view open are polled (SPEC-2026-live-energy-data §6.2).
    "poll-live-sources": {
        "task": "metering.tasks.poll_live_sources",
        "schedule": float(LIVE_PULL_INTERVAL_S),
    },
    "refresh-production-forecasts": {
        "task": "metering.tasks.refresh_production_forecasts",
        "schedule": float(FORECAST_REFRESH_INTERVAL_S),
    },
    # The consent boundary: a source stops when its participant stops holding the meter.
    "disable-orphaned-supplementary-sources": {
        "task": "metering.tasks.disable_orphaned_supplementary_sources",
        "schedule": 24 * 60 * 60.0,
    },
}

# ── Async export jobs (ADR 0017) ────────────────────────────────────────────
# Completed export artifacts (annual statements and participant data) are kept for
# this long after completion, then deleted by the periodic sweep
# (exports.tasks.sweep_export_jobs). Job metadata rows are retained.
EXPORT_RETENTION_HOURS = env.int("EXPORT_RETENTION_HOURS", default=24)

# Soft time budget for one export job's render, in seconds (a hard limit
# runs a grace above it). Rendering is serial per job, so this bounds how
# long one job may occupy a worker before it is failed as stalled.
EXPORT_RUNNER_TIMEOUT_S = env.int("EXPORT_RUNNER_TIMEOUT_S", default=1800)

# ── Backups (SPEC-2026-09-backup-and-restore, ADR 0023 / 0024) ────────────────
# Optional, rotatable keys for backup artifacts and stored destination secrets.
# The first key encrypts; every key can decrypt. Deliberately independent of
# MFA_ENCRYPTION_KEYS and SECRET_KEY (ADR 0024). With none set, archives are
# written in the clear and every surface says so — unless BACKUP_REQUIRE_ENCRYPTION
# refuses to create them (the production default).
BACKUP_ENCRYPTION_KEYS = env.list("BACKUP_ENCRYPTION_KEYS", default=[])


def _check_signing_key_reuse():
    # Django overlays PASSWORD on OPTIONS. libpq uses PGPASSWORD as a fallback.
    password = (
        _database.get("PASSWORD")
        or _database.get("OPTIONS", {}).get("password")
        or os.environ.get("PGPASSWORD", "")
    )
    if not isinstance(password, str):
        raise ImproperlyConfigured("Specify only one password in DATABASE_URL.")
    signing_keys = {SECRET_KEY: "SECRET_KEY", JWT_SIGNING_KEY: "JWT_SIGNING_KEY"}
    for source, values in (
        ("the database password", [password]),
        ("MFA_ENCRYPTION_KEYS", MFA_ENCRYPTION_KEYS),
        ("INTEGRATION_ENCRYPTION_KEYS", INTEGRATION_ENCRYPTION_KEYS),
        ("BACKUP_ENCRYPTION_KEYS", BACKUP_ENCRYPTION_KEYS),
    ):
        for value in values:
            if name := signing_keys.get(value.strip()):
                raise ImproperlyConfigured(
                    f"{name} matches {source}. Replace {name} and preserve the database and encryption keys."
                )


if not DEBUG:
    _check_signing_key_reuse()

# Fail closed in production: refuse new backups with no usable key.
# Permissive in DEBUG; an explicit value wins (see backend/.env.example).
BACKUP_REQUIRE_ENCRYPTION = env.bool("BACKUP_REQUIRE_ENCRYPTION", default=not DEBUG)

# S3 credentials from the environment override any stored on a destination, so
# a hardened deployment can keep them out of the database entirely.
BACKUP_S3_ACCESS_KEY_ID = env("BACKUP_S3_ACCESS_KEY_ID", default="")
BACKUP_S3_SECRET_ACCESS_KEY = env("BACKUP_S3_SECRET_ACCESS_KEY", default="")

# Where archives are assembled before they are moved to their destination. Must
# have room for one full archive (and a second copy while encrypting).
BACKUP_WORK_DIR = env("BACKUP_WORK_DIR", default="")

# Soft time budget for one backup run, in seconds (a hard limit runs a grace
# above it), as EXPORT_RUNNER_TIMEOUT_S does for export jobs.
BACKUP_RUNNER_TIMEOUT_S = env.int("BACKUP_RUNNER_TIMEOUT_S", default=10800)

# A safety backup (taken before a per-ZEV restore) is the way back from that
# restore, not a routine backup, so it expires by date instead of by count.
# ``0`` keeps them until an administrator deletes them.
BACKUP_SAFETY_RETENTION_DAYS = env.int("BACKUP_SAFETY_RETENTION_DAYS", default=30)

# ── Privacy retention (privacy.sweep) ─────────────────────────────────────────
# Days before personal data nothing else expires is scrubbed by the daily sweep
# (`manage.py openzev_privacy_sweep`). 0 switches a step off.
# Audit events keep who/what/when; only their IP address and user agent go.
PRIVACY_AUDIT_NETWORK_RETENTION_DAYS = env.int("PRIVACY_AUDIT_NETWORK_RETENTION_DAYS", default=365)
# Invoice email logs keep status and timing; recipient and error text go.
PRIVACY_EMAIL_LOG_RETENTION_DAYS = env.int("PRIVACY_EMAIL_LOG_RETENTION_DAYS", default=730)
# Payments from bank files keep date, amount and reference; the payer's name and text go.
PRIVACY_BANK_PAYER_RETENTION_DAYS = env.int("PRIVACY_BANK_PAYER_RETENTION_DAYS", default=730)
# Consumed, revoked or expired one-time tokens are deleted this long after they stopped working.
PRIVACY_TOKEN_GRACE_DAYS = env.int("PRIVACY_TOKEN_GRACE_DAYS", default=30)
# In-app notifications: read ones go this long after they were read, unread ones this long after they arrived.
PRIVACY_NOTIFICATION_READ_RETENTION_DAYS = env.int("PRIVACY_NOTIFICATION_READ_RETENTION_DAYS", default=30)
PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS = env.int("PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS", default=180)
