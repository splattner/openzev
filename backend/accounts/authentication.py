import logging

from django.core.cache import cache
from redis.exceptions import RedisError
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, SessionAuthentication, get_authorization_header
from rest_framework.permissions import SAFE_METHODS
from rest_framework_simplejwt.authentication import JWTAuthentication

from config.logging import Event

from .api_keys import split_key, touch_last_used, verify_secret
from .cookies import ACCESS_COOKIE, read_cookie
from .jwt_utils import IMPERSONATOR_CLAIM, impersonator_of
from .session_revocation import live_session, lock_current_session, matches_page
from . import privileged_mfa


def enforce_csrf(request) -> None:
    try:
        SessionAuthentication().enforce_csrf(request)
    except exceptions.PermissionDenied as exc:
        # Never log the reason itself. It can contain the submitted Origin or Referer.
        reason = str(exc.detail).removeprefix("CSRF Failed: ")
        category = next((code for prefix, code in (
            ("Origin checking", "csrf_origin"), ("Referer checking", "csrf_referer"),
            ("CSRF cookie", "csrf_cookie"), ("CSRF token", "csrf_token"),
        ) if reason.startswith(prefix)), "csrf_failed")
        logging.getLogger(__name__).warning(Event.REQUEST_REJECTED, extra={"error_code": category})
        raise exceptions.PermissionDenied({
            "code": "csrf_failed", "detail": "CSRF check failed. Allow cookies and try again.",
        }) from None


class CookieJWTAuthentication(JWTAuthentication):
    """JWT authentication that prefers the Authorization header and falls back to the httpOnly cookie."""

    ending_impersonation = False

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        session = live_session(validated_token, user)
        if not session and not (self.ending_impersonation and impersonator_of(validated_token)
                                and validated_token.get("sv") == user.session_version):
            raise exceptions.AuthenticationFailed("This session has been signed out.", code="session_revoked")
        validated_token.browser_session = session
        return user

    def authenticate(self, request):
        # Prefer the Authorization header (API clients / backward-compat)
        header = self.get_header(request)
        if header:
            # Leave ``Api-Key`` credentials to ApiKeyAuthentication rather than
            # failing the request with "token not valid".
            parts = header.split()
            if parts and parts[0].lower() == b"api-key":
                return None
            result = super().authenticate(request)
        else:
            # Fall back to the httpOnly cookie set by the login endpoint
            raw_token = read_cookie(request, ACCESS_COOKIE)
            if raw_token is None:
                return None

            # A cookie the browser sends on its own is not a credential the
            # caller chose to present. Expired, signed-out or otherwise stale,
            # it must read as "no credentials" — raising here would turn the
            # public login-page endpoints (AllowAny) into 401s for anyone
            # holding a dead cookie, and the client cannot refresh its way out
            # once the refresh cookie is gone too. Protected views still answer
            # 401 (NotAuthenticated), so the refresh flow is unchanged.
            try:
                validated_token = self.get_validated_token(raw_token)
                user = self.get_user(validated_token)
            except exceptions.AuthenticationFailed:
                return None

            if request.method not in SAFE_METHODS:
                enforce_csrf(request)

            session = validated_token.browser_session
            if session is not None and not matches_page(request, session):
                raise exceptions.AuthenticationFailed({
                    "detail": "This page belongs to another session.", "code": "session_changed",
                })
            result = (user, validated_token)

        if result is not None:
            # Audit events inside authentication cannot read request.auth without recursing.
            request.browser_session = result[1].browser_session
            request.impersonator_id = impersonator_of(result[1])
            enforce_impersonation_limits(request, *result)
            privileged_mfa.enforce(request, *result)
            enforce_initial_password(request, result[0])
            privileged_mfa.remember_write_proof(*result)
            enforce_mfa_enrolment(request, *result)
        return result


# Finish or leave setup, or provide independent proof. Enrol new factors afterwards.
SETUP_METHODS = {
    "GET": {"me", "mfa-status", "oauth-providers-public", "oauth-callback", "registration-enabled"},
    "POST": {
        "change-password", "set-initial-password", "reset-password", "reauth",
        "password-reset-request", "password-reset-confirm", "sessions-revoke-own",
        "token_refresh", "token-mfa", "stop-impersonation", "verify-email",
        "passkey-authenticate-begin", "passkey-authenticate-complete",
        "oauth-login-initiate", "oauth-token-exchange",
    },
}


def enforce_initial_password(request, user) -> None:
    """Enforce the live account state for every JWT, including safe methods."""
    if not user.must_change_password:
        return
    match = getattr(request, "resolver_match", None)
    method = "GET" if request.method == "HEAD" else request.method
    if (_view_is_in_accounts_app(request)
            and getattr(match, "url_name", None) in SETUP_METHODS.get(method, ())):
        return
    # Authentication precedes throttling. Record the first refusal per minute
    # separately for reads and writes. Cache outages must never allow access.
    key = f"setup-denied:{user.pk}:{user.session_version}:{method in SAFE_METHODS}"
    try:
        record = cache.add(key, True, timeout=60)
    except (RedisError, OSError):
        record = True
    if record:
        _audit_enrolment_required(request, user, password=True)
    raise exceptions.PermissionDenied({
        "code": "initial_password_required",
        "detail": "Set your password before continuing.",
    })


def lock_credential_issuer(request):
    """Recheck a credential-issuing request inside the write transaction."""
    from .models import ApiKey, User

    if isinstance(request.auth, ApiKey):
        # Writable API keys may create supplementary sources.
        user = User.objects.locked().filter(pk=request.user.pk, is_active=True).first()
        key = ApiKey.objects.select_for_update().filter(pk=request.auth.pk, user=user).first()
        if user is None or key is None or not key.is_active or key.read_only:
            raise exceptions.AuthenticationFailed("Invalid API key.")
    else:
        user = lock_current_session(request)
    if user.must_change_password:
        # The credential was accepted before the transaction, then invalidated.
        raise exceptions.AuthenticationFailed("This session has been signed out.", code="session_revoked")
    return user


# Default-deny account writes during impersonation, including newly added URLs.
# Authentication enforces this even when a view replaces its permission classes.
# URL name -> methods allowed even during impersonation, or ``None`` for all.
IMPERSONATION_ALLOWED_URL_NAMES: dict[str, frozenset[str] | None] = {
    "session-activity": None,
    "token_refresh": None,
    "token-mfa": None,
    "stop-impersonation": None,
    "logout": None,
    # SelfUserSerializer makes security fields read-only.
    "me": frozenset({"PATCH"}),
    # Revoking a key removes capability instead of granting it.
    "api-key-detail": frozenset({"DELETE"}),
}

NOT_WHILE_IMPERSONATING = {"detail": "This is not available while impersonating another account."}


def enforce_impersonation_limits(request, user, token) -> None:
    """Limit account writes; external issuers use NotWhileImpersonating."""
    if request.method in SAFE_METHODS or impersonator_of(token) is None:
        return
    if not _view_is_in_accounts_app(request):
        return

    url_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
    allowed_methods = IMPERSONATION_ALLOWED_URL_NAMES.get(url_name, frozenset())
    if allowed_methods is None or request.method in allowed_methods:
        return

    audit_impersonation_refusal(request, user)
    raise exceptions.PermissionDenied(NOT_WHILE_IMPERSONATING)


def audit_impersonation_refusal(request, user) -> None:
    from audit.models import AuditActionCategory, AuditEventStatus
    from audit.services import record_audit_event

    url_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.AUTH,
        action_type="auth.impersonation.refused",
        target_type="accounts.User",
        target=user,
        target_id=str(user.pk),
        target_display=user.email or user.username,
        summary=f"Refused {request.method} {url_name or request.path} during "
                f"impersonation of {user.email or user.username}.",
        user=user,
        status=AuditEventStatus.DENIED,
        metadata={
            "method": request.method,
            "url_name": url_name,
        },
    )


# Overdue users can still enrol, recover and secure their own account.
# Map URL names to exempt methods (None means all). Keep key creation,
# MFA policy changes and actions on other accounts subject to the gate
# (two-factor authentication spec §7.3).
MFA_ENROLMENT_EXEMPT_URL_NAMES: dict[str, frozenset[str] | None] = {
    # Refreshing a still-live session must never depend on the very policy
    # that session might be blocked by.
    "session-activity": None,
    "token_refresh": None,
    "token-mfa": None,
    "oauth-login-initiate": None,
    "oauth-token-exchange": None,
    "verify-email": None,
    "register": None,
    "logout": None,
    # SelfUserSerializer keeps email, role and account status read-only.
    "me": None,
    "reauth": None,
    "change-password": None,
    "set-initial-password": None,
    "reset-password": None,
    "email-change-request": None,
    "email-change-confirm": None,
    "password-reset-request": None,
    "password-reset-confirm": None,
    "sessions-revoke-own": None,
    "session-revoke": None,
    "sessions-inspect": None,
    "mfa-totp-device": None,
    "mfa-totp-confirm": None,
    "mfa-recovery-codes": None,
    "passkey-register-begin": None,
    "passkey-register-complete": None,
    "passkey-detail": None,
    "passkey-authenticate-begin": None,
    "passkey-authenticate-complete": None,
    "oauth-link-initiate": None,
    "social-account-delete": None,
    # Revoking a key removes capability; renaming or minting one does not,
    # so only DELETE is exempt.
    "api-key-detail": frozenset({"DELETE"}),
}


def enforce_mfa_enrolment(request, user, token) -> None:
    """Block JWT writes after the MFA enrolment grace period.

    Safe methods stay available. Impersonation follows MfaEnrolmentGate:
    admins cannot enrol a factor on another account's behalf.

    API keys use a separate authentication class. They cannot complete
    interactive enrolment and their allowlist excludes MFA, login and
    key management. Gating new keys here prevents an overdue user from
    bypassing the JWT write restriction with a fresh key.
    """
    if request.method in SAFE_METHODS or token.get(IMPERSONATOR_CLAIM):
        return

    url_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
    exempt_methods = MFA_ENROLMENT_EXEMPT_URL_NAMES.get(url_name, frozenset())
    if exempt_methods is None or request.method in exempt_methods:
        return

    from .models import AppSettings

    app_settings = AppSettings.load()
    if not app_settings.mfa_required:
        return

    from . import mfa

    status = mfa.compliance_status(user, app_settings=app_settings, has_factor=mfa.has_any_factor(user))
    if status is None or status["status"] != "overdue":
        return

    _audit_enrolment_required(request, user)
    raise exceptions.PermissionDenied({
        "detail": "Set up two-factor authentication to continue.",
        "code": "mfa_enrolment_required",
    })


def _audit_enrolment_required(request, user, *, password=False) -> None:
    from audit.models import AuditActionCategory, AuditEventStatus
    from audit.services import record_audit_event

    url_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.AUTH,
        action_type="auth.initial_password_required" if password else "auth.mfa.enrolment_required",
        target_type="accounts.User",
        target=user,
        target_id=str(user.pk),
        target_display=user.email or user.username,
        summary=(
            f"Password setup required before {request.method} {url_name or 'this action'}."
            if password else f"Refused {request.method} {url_name or request.path} for "
            f"{user.email or user.username}: two-factor authentication is overdue."
        ),
        user=user,
        status=AuditEventStatus.DENIED,
        metadata={"method": request.method, "url_name": url_name},
    )


# ── API key scope rules ───────────────────────────────────────────────────────
#
# The ``accounts`` app is default-deny for API keys: it holds every endpoint
# that mints a session, changes how the owner authenticates, or manages keys
# themselves. A key that can reach those is not a revocable credential — it is a
# permanent account takeover, because the holder can mint a browser session,
# change the password, impersonate somebody, or issue fresh keys so revoking the
# leaked one achieves nothing.
#
# Default-deny rather than a deny-list: a new endpoint added to ``accounts``
# tomorrow is closed until somebody deliberately opens it. A deny-list would
# have to be remembered, and forgetting it fails silently.
#
# Maps URL name → allowed methods, or ``None`` for "all methods".
ACCOUNTS_API_KEY_ALLOWLIST: dict[str, frozenset[str] | None] = {
    "me": SAFE_METHODS,
    "app-settings": SAFE_METHODS,
    "feature-flags-list": SAFE_METHODS,
    "registration-enabled": SAFE_METHODS,
    "user-list-create": SAFE_METHODS,
    "user-detail": SAFE_METHODS,
    # Billing configuration, not a credential surface — admin automation is a
    # plausible use, so writes are allowed subject to the view's own permissions.
    "vat-rate-list-create": None,
    "vat-rate-detail": None,
}


def _view_is_in_accounts_app(request) -> bool:
    resolver_match = getattr(request, "resolver_match", None)
    if resolver_match is None:
        # No resolved view means we cannot prove the request is safe. Closed.
        return True
    module = getattr(resolver_match.func, "__module__", "") or ""
    return module == "accounts" or module.startswith("accounts.")


def check_api_key_scope(request) -> None:
    """Raise ``PermissionDenied`` if this request is out of scope for a key.

    Enforced here rather than in ``DEFAULT_PERMISSION_CLASSES`` because DRF
    *replaces* the default permissions when a view declares its own, and nearly
    every view in this project does — a default permission would be silently
    skipped on exactly the endpoints that matter. An authentication class runs
    for every request that uses it, and a view can only escape it by dropping
    key authentication altogether, which fails closed.
    """
    if not _view_is_in_accounts_app(request):
        return

    denied = exceptions.PermissionDenied(
        "This endpoint cannot be used with an API key. Sign in instead."
    )

    url_name = getattr(getattr(request, "resolver_match", None), "url_name", None)
    if url_name not in ACCOUNTS_API_KEY_ALLOWLIST:
        raise denied

    allowed_methods = ACCOUNTS_API_KEY_ALLOWLIST[url_name]
    if allowed_methods is not None and request.method not in allowed_methods:
        raise denied


class ApiKeyAuthentication(BaseAuthentication):
    """``Authorization: Api-Key ozv_<prefix>_<secret>``.

    Returns ``(user, api_key)`` so ``request.auth`` carries the credential and
    downstream code can tell a script apart from a browser session.
    """

    keyword = b"Api-Key"

    def authenticate(self, request):
        auth_header = get_authorization_header(request).split()
        if not auth_header or auth_header[0].lower() != self.keyword.lower():
            return None
        if len(auth_header) != 2:
            raise exceptions.AuthenticationFailed(
                "Invalid Api-Key header. Expected 'Api-Key <key>'."
            )

        try:
            raw_key = auth_header[1].decode("utf-8")
        except UnicodeError:
            raise exceptions.AuthenticationFailed("Invalid Api-Key header encoding.")

        return self._authenticate_key(request, raw_key)

    def _authenticate_key(self, request, raw_key):
        api_key = self._resolve_key(raw_key)
        self._enforce_scope(request, api_key)
        if touch_last_used(api_key):
            # The write may have waited for a reset or a grant change.
            api_key = self._resolve_key(raw_key)
            self._enforce_scope(request, api_key)
        return api_key.user, api_key

    def authenticate_header(self, request):
        # Drives the WWW-Authenticate header, which is what makes DRF answer
        # 401 rather than 403 for an unauthenticated request.
        return "Api-Key"

    # ── internals ────────────────────────────────────────────────────────────

    def _resolve_key(self, raw_key: str):
        from .models import ApiKey

        # One generic message for every failure mode: a caller learns whether
        # their key works, not whether a prefix exists.
        invalid = exceptions.AuthenticationFailed("Invalid or expired API key.")

        split = split_key(raw_key)
        if split is None:
            raise invalid
        prefix, secret = split

        try:
            api_key = ApiKey.objects.select_related("user").get(prefix=prefix)
        except ApiKey.DoesNotExist:
            raise invalid

        if not verify_secret(secret, api_key.hashed_key):
            raise invalid
        privileged_mfa.check_key_access(api_key, api_key.user)
        privileged_mfa.remember_write_proof(api_key.user, api_key)
        return api_key

    def _enforce_scope(self, request, api_key) -> None:
        if api_key.read_only and request.method not in SAFE_METHODS:
            raise exceptions.PermissionDenied("This API key is read-only.")

        check_api_key_scope(request)

        # Mark the request so audit events can name the credential. Set on both
        # the DRF request and the underlying HttpRequest: views pass either.
        request.audit_source = "api_key"
        request.api_key = api_key
        underlying = getattr(request, "_request", None)
        if underlying is not None:
            underlying.audit_source = "api_key"
            underlying.api_key = api_key
