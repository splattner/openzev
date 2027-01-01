"""Account-wide MFA for live privileged authority (ADR 0068)."""

from datetime import timedelta

from django.conf import settings
from django.http import Http404
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event_best_effort
from zev.access import viewable_zev_ids
from zev.models import TeamMembership

from . import mfa
from .jwt_utils import (
    IMPERSONATOR_CLAIM, IMPERSONATOR_SESSION_CLAIM, MFA_SETUP_CLAIM, MFA_VERIFIED_CLAIM,
    INDEPENDENT_SETUP_CLAIM, SESSION_CLAIM, SESSION_ID_CLAIM, SETUP_DEADLINE_CLAIM,
    SOURCE_CLAIM, impersonator_of, is_participant_link_session,
)
from .models import ApiKey, MfaRecoveryCode, TotpDevice

SETUP_WINDOW = timedelta(minutes=15)


def enforcing():
    at = settings.PRIVILEGED_MFA_ENFORCE_AT
    return at is None or timezone.now() >= at


def privileged(user):
    # viewable includes manager, viewer, current team grants and managing
    # party roles through the account, a participation or a team.
    return (
        user.is_admin or user.may_create_zev or bool(viewable_zev_ids(user))
        or user.team_memberships.filter(role=TeamMembership.Role.ADMIN, team__retired_at=None).exists()
    )


def verified(token):
    return (hasattr(token, "get") and token.get(MFA_VERIFIED_CLAIM) is True
            and not is_participant_link_session(token))


def remember_write_proof(user, token):
    """Keep just the claims needed after a lock wait, never a reusable credential."""
    if isinstance(token, ApiKey):
        user._mfa_write_proof = {"key_id": token.pk}
        return
    user._mfa_write_proof = {
        **{key: token.get(key) for key in (
            jwt_settings.USER_ID_CLAIM, SESSION_ID_CLAIM, "exp", SETUP_DEADLINE_CLAIM,
            INDEPENDENT_SETUP_CLAIM, MFA_SETUP_CLAIM,
        )},
        MFA_VERIFIED_CLAIM: verified(token),
        IMPERSONATOR_CLAIM: impersonator_of(token),
        IMPERSONATOR_SESSION_CLAIM: token.get(IMPERSONATOR_SESSION_CLAIM),
        SESSION_CLAIM: token.get(SESSION_CLAIM, 0),
        SOURCE_CLAIM: token.get(SOURCE_CLAIM),
    }


def check_key_access(key, user):
    """Apply the same credential policy on authentication and after a lock wait."""
    if not key or not key.is_active or user.must_change_password:
        raise AuthenticationFailed("Invalid or expired API key.")
    if not user.is_active:
        raise AuthenticationFailed("User inactive or deleted.")
    if enforcing() and not key.issued_with_mfa and privileged(user):
        raise AuthenticationFailed("Invalid or expired API key.")


def recheck_write(user):
    proof = getattr(user, "_mfa_write_proof", None)
    if proof is None:
        return
    # Session and key revocation is immediate even during a staged rollout.
    if "key_id" in proof:
        key = ApiKey.objects.filter(pk=proof["key_id"], user=user).first()
        check_key_access(key, user)
        return

    from .session_revocation import is_session_current

    if not is_session_current(proof, user):
        raise AuthenticationFailed("This session has been signed out.", code="session_revoked")
    if impersonator_of(proof):
        return
    if enforcing() and (not verified(proof) or user.must_change_password) and privileged(user):
        raise PrivilegedMfaRequired(user, "sign_in")


def restriction(user, token):
    """The only states a restricted /me may disclose to the browser."""
    if not enforcing():
        return None
    if impersonator_of(token):
        # The issuing administrator's session is checked by is_session_current.
        return None if verified(token) else "sign_in"
    if verified(token) and not user.must_change_password:
        return None
    until = token.get(MFA_SETUP_CLAIM) if hasattr(token, "get") else None
    if not privileged(user):
        # Losing the grant must not promote a setup-only cookie to a full session.
        return "sign_in" if until is not None else None
    if type(until) is not int or timezone.now().timestamp() >= until or is_participant_link_session(token):
        return "sign_in"
    if user.must_change_password:
        return "password" if verified(token) or not mfa.has_any_factor(user) else "sign_in"
    return "sign_in" if mfa.has_any_factor(user) else "enrol"


# Public sign-in ceremonies verify their own proof. Nothing here grants a
# permission to the account behind the cookie. Keep the list method-specific.
PUBLIC = {
    "GET": {"oauth-providers-public", "registration-enabled", "privacy-notice"},
    "POST": {
        "token_obtain_pair", "token_refresh", "token-mfa", "logout",
        "password-reset-request", "password-reset-confirm", "verify-email", "email-change-confirm", "register",
        "passkey-authenticate-begin", "passkey-authenticate-complete",
        "oauth-login-initiate", "oauth-token-exchange", "stop-impersonation",
    },
}
FIRST_FACTOR = {
    "mfa-totp-device", "mfa-totp-confirm", "passkey-register-begin", "passkey-register-complete",
}


def enforce(request, user, token):
    """Run at authentication and again under the user lock for credential writes."""
    from .authentication import _view_is_in_accounts_app

    match = getattr(request, "resolver_match", None)
    name = getattr(match, "url_name", None)
    method = "GET" if request.method == "HEAD" else request.method
    account_route = match is not None and _view_is_in_accounts_app(request)
    if account_route and name in PUBLIC.get(method, ()):
        return
    state = restriction(user, token)
    if state is None:
        return
    if account_route:
        if method == "GET" and name == "me":
            return  # me returns only the setup profile
        if state in {"enrol", "password"} and method == "POST":
            if name == "reauth":
                return  # Confirm the permitted setup operation without upgrading the session.
            if user.must_change_password and name == "change-password":
                return
            if not user.must_change_password and name in FIRST_FACTOR:
                return
            # First-use setup also replaces temporary passwords.
            if name == "set-initial-password" and user.must_change_password:
                return
    raise PrivilegedMfaRequired(user, state)


class PrivilegedMfaRequired(PermissionDenied):
    """Record one denial at the API boundary, outside the rejected write."""

    def __init__(self, user, step):
        self.actor = user
        self.step = step
        super().__init__({
            "code": "privileged_mfa_required",
            "detail": "Sign in with two-factor authentication to continue.",
        })

    def record_denial(self, request):
        match = getattr(request, "resolver_match", None)
        record_audit_event_best_effort(
            request=request, user=self.actor, action_category=AuditActionCategory.AUTH,
            action_type="auth.mfa.privileged_required", status=AuditEventStatus.DENIED,
            target_type="accounts.User", target=self.actor, target_id=str(self.actor.pk),
            summary="Privileged request requires two-factor authentication.",
            metadata={"method": request.method, "url_name": getattr(match, "url_name", None), "step": self.step},
        )


def revoke_verified_keys(user):
    now = timezone.now()
    return {
        "verified_keys_revoked": ApiKey.objects.filter(
            user=user, issued_with_mfa=True, revoked_at=None,
        ).update(revoked_at=now),
        "analytics_tokens_revoked": user.analytics_tokens.filter(
            issued_with_mfa=True, revoked_at=None,
        ).update(revoked_at=now),
    }


def reset_factors(user):
    """Caller holds the user lock and revokes sessions in the same transaction."""
    removed = {
        "totp": TotpDevice.objects.filter(user=user).delete()[0],
        "passkeys": user.webauthn_credentials.all().delete()[0],
        "recovery_codes": MfaRecoveryCode.objects.filter(user=user).delete()[0],
    }
    return removed, revoke_verified_keys(user)


class AdminMfaBoundary(MiddlewareMixin):
    """Django admin uses separate password-only sessions, including pre-cutover cookies."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.resolver_match.app_name == "admin" and enforcing():
            raise Http404
