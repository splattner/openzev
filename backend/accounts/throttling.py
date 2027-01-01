import logging

from redis.exceptions import RedisError
from rest_framework.exceptions import APIException, ParseError
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

from config.logging import Event
from config.workload_metrics import record_rejection
from . import login_limits, public_links

logger = logging.getLogger(__name__)


class _CountRejections:
    """Count each rejected scope before DRF combines decisions."""

    def throttle_failure(self):
        record_rejection(self.scope)
        return super().throttle_failure()


class InstrumentedRateThrottle(_CountRejections, SimpleRateThrottle):
    """Count rejections for a custom throttle key."""


class AccountRateThrottle(_CountRejections, UserRateThrottle):
    """Count rejections using DRF's user and anonymous keys."""


class RegistrationUnavailable(APIException):
    status_code = 503
    default_code = "registration_unavailable"
    default_detail = {
        "code": default_code,
        "detail": "Registration is temporarily unavailable. Try again later.",
    }


class ApiKeyRateThrottle(InstrumentedRateThrottle):
    """Rate-limit requests authenticated with an API key.

    The general budget is per key and exempts browser sessions. Endpoint-specific
    account budgets, including audit lists, are shared by keys and browsers.
    """

    scope = "api_key"

    def get_cache_key(self, request, view):
        from .models import ApiKey

        # An MCP tool's in-process sub-request (mcp_server/dispatch.py) is
        # forced-authenticated with the same API key that already paid for one
        # throttle hit on the outer MCP call. Without this, a tool that fans
        # out to several REST views would spend the caller's whole hourly
        # budget on a single question. ``mcp_subrequest`` is only ever set on
        # the raw ``HttpRequest`` built by the dispatcher, never by a real
        # client, so this cannot be used to bypass throttling from outside.
        if getattr(request, "mcp_subrequest", False):
            return None

        api_key = getattr(request, "auth", None)
        if not isinstance(api_key, ApiKey):
            return None
        return self.cache_format % {"scope": self.scope, "ident": str(api_key.pk)}


class AuthRateThrottle(InstrumentedRateThrottle):
    """Per-IP rate limit with a separate scope for each public auth endpoint."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class AuthLoginThrottle(AuthRateThrottle):
    scope = "auth_login"

    def get_cache_key(self, request, view):
        return login_limits.network_key(request)

    def allow_request(self, request, view):
        if self.rate is None:
            return True
        self._wait = login_limits.network_wait(self.get_cache_key(request, view), self.num_requests, self.duration)
        return self._wait is None or self.throttle_failure()

    def wait(self):
        return self._wait


class AuthRefreshThrottle(AuthRateThrottle):
    scope = "auth_refresh"


class AuthRegisterThrottle(AuthRateThrottle):
    scope = "auth_register"

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except (RedisError, OSError) as exc:
            logger.error(Event.LINK_QUEUE_FAILED, extra={"error_code": "link_throttle", "exception_class": type(exc)})
            raise RegistrationUnavailable from None


class AuthVerifyThrottle(AuthRateThrottle):
    scope = "auth_verify"


class AuthPasswordResetThrottle(AuthRateThrottle):
    """Per-IP budget on asking for a password-reset mail. The per-address mail
    cooldown bounds one mailbox; this bounds one caller sweeping many."""

    scope = "auth_password_reset"


class AuthOAuthInitiateThrottle(AuthRateThrottle):
    scope = "auth_oauth_initiate"


class AuthOAuthExchangeThrottle(AuthRateThrottle):
    scope = "auth_oauth_exchange"


class AuthPasskeyThrottle(AuthRateThrottle):
    """Per-IP budget on the passkey authentication ceremony. Unlike
    ``AuthMfaThrottle`` there is no account to key on before the assertion
    is verified — a discoverable-credential login names nobody up front."""

    scope = "auth_passkey"


class AuthEmailChangeThrottle(AccountRateThrottle):
    """Per-account budget on asking to change the sign-in address. The request
    checks the current password, so this also bounds password guessing by
    someone holding a session."""

    scope = "auth_email_change"


class MfaSetupThrottle(AccountRateThrottle):
    """Share an account budget across the three routes that can hash a set of ten codes."""

    scope = "mfa_setup"

    def allow_request(self, request, view):
        return request.method != "POST" or super().allow_request(request, view)


class MfaSetupPreflightThrottle(MfaSetupThrottle):
    """Check before a device creates a credential. Charge only at completion."""

    def throttle_success(self):
        # Leave the history untouched. Completion rechecks the shared budget.
        return True


class AuthMfaThrottle(InstrumentedRateThrottle):
    """Limit MFA attempts per account. Use the client IP when the challenge cannot be resolved."""

    scope = "auth_mfa"

    def allow_request(self, request, view):
        # Account lookup needs JSON. Charge malformed requests to the IP
        # before returning the parse error, and let the limit take precedence.
        self.parse_error = None
        allowed = super().allow_request(request, view)
        if allowed and self.parse_error:
            raise self.parse_error
        return allowed

    def get_cache_key(self, request, view):
        from . import mfa

        try:
            data = request.data
        except ParseError as exc:
            self.parse_error = exc
            data = None
        token = str(data.get("mfa_token") or "") if isinstance(data, dict) else ""
        try:
            challenge = mfa.resolve_challenge(token)
            ident = str(challenge.user.pk)
        except mfa.MfaChallengeError:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class ImportThrottle(AccountRateThrottle):
    """Per-user budget for metering and participant imports."""

    scope = "import"


class InboxUploadThrottle(AccountRateThrottle):
    """Share the operator's PDF check budget across API keys and the browser."""

    scope = "inbox_upload"


class AuditListThrottle(AccountRateThrottle):
    """Per-account budget shared by audit lists, searches and exports."""

    scope = "audit_list"


class TransferArchiveThrottle(AccountRateThrottle):
    """Per-user budget for whole-ZEV transfer archive import/inspect."""

    scope = "transfer_import"


class InvoiceLinkThrottle(InstrumentedRateThrottle):
    """Rate-limit the unauthenticated invoice-link endpoints, by IP.

    The prefix is 16 hex characters guarding a 256-bit secret, so enumeration
    is already hopeless on entropy alone. This exists so it is also cheap to
    refuse, and so one leaked link cannot be used to hammer the endpoint.
    """

    scope = "invoice_link"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class MagicLinkRequestThrottle(InstrumentedRateThrottle):
    """Bound magic-link requests **per invoice link**, not per IP.

    A leaked invoice is the realistic abuse here: whoever holds it can ask for
    a link to the participant's mailbox over and over. Keying on the invoice
    prefix caps that at a handful an hour no matter where the requests come
    from, which keying on IP would not.

    ``InvoiceLinkThrottle`` still applies the per-IP ceiling on the same view.
    """

    scope = "magic_link_request"

    def get_cache_key(self, request, view):
        prefix, _ = public_links.credentials_from_body(request.data)
        if not public_links.valid_prefix(prefix):
            return None
        return self.cache_format % {"scope": self.scope, "ident": prefix}


class OnboardingLinkThrottle(InstrumentedRateThrottle):
    """Rate-limit the unauthenticated onboarding-consume endpoint, by IP.

    Same reasoning as ``InvoiceLinkThrottle``: the prefix guards a 256-bit
    secret, so this is not defending against a guessed token, only against
    hammering the endpoint with whatever token was leaked.
    """

    scope = "onboarding_link"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }
