from enum import StrEnum

from django.db import transaction
from django.middleware.csrf import rotate_token
from django.utils import timezone
from rest_framework.exceptions import ParseError
from rest_framework.request import Request
from rest_framework.response import Response

from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event

from . import magic_links, mfa, privileged_mfa
from .cookies import ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE, clear_auth_cookies, read_cookie, set_auth_cookies
from .jwt_utils import make_jwt_for_user, record_login
from .models import User


class SignInMethod(StrEnum):
    PASSWORD = "password"
    EMAIL_VERIFICATION = "email_verification"
    PASSKEY = "passkey"
    OAUTH = "oauth"
    ONBOARDING_LINK = "onboarding_link"
    INVOICE_LINK = "invoice_link"
    LEGACY_PARTICIPANT_LINK = "participant_link"


LINK_SOURCES = {
    SignInMethod.ONBOARDING_LINK: AuditEventSource.ONBOARDING_LINK,
    SignInMethod.INVOICE_LINK: AuditEventSource.INVOICE_LINK,
}


def sign_in_payload(request: Request) -> dict:
    """Require an object, including for empty options, after the IP throttle."""
    if request.stream is None or not isinstance(request.data, dict):
        raise ParseError("Expected a JSON object.")
    return request.data


def complete_sign_in(
    request: Request,
    user: User,
    *,
    method: SignInMethod,
    local_mfa: mfa.LocalMfa = mfa.LocalMfa.CHECK,
    participant_link: bool = False,
    password_recovery: bool = False,
    challenge_participant_link: bool | None = None,
    success_body: dict | None = None,
) -> Response:
    """Call after credential verification, holding the user lock for link recovery."""
    if not isinstance(method, SignInMethod) or not isinstance(local_mfa, mfa.LocalMfa):
        raise ValueError("Expected SignInMethod and LocalMfa values.")
    second_step = local_mfa in {mfa.LocalMfa.TOTP, mfa.LocalMfa.RECOVERY_CODE}
    omit_local = method is SignInMethod.PASSKEY or (method is SignInMethod.OAUTH and not second_step)
    if (local_mfa is mfa.LocalMfa.NOT_REQUIRED) != omit_local:
        raise ValueError("Only passkey and OAuth sign-in may omit local MFA.")
    link_method = method in LINK_SOURCES or method is SignInMethod.LEGACY_PARTICIPANT_LINK
    if link_method != password_recovery or (password_recovery and not participant_link):
        raise ValueError("Password recovery requires proof and provenance from a participant link.")
    if method is SignInMethod.LEGACY_PARTICIPANT_LINK and local_mfa is mfa.LocalMfa.CHECK:
        raise ValueError("The legacy link method is only used to complete an existing MFA challenge.")
    if challenge_participant_link is not None and (
        method is not SignInMethod.EMAIL_VERIFICATION or local_mfa is not mfa.LocalMfa.CHECK
    ):
        raise ValueError("Separate challenge provenance applies only to email verification.")

    # Fail closed if a new sign-in view forgets the pre-authentication check.
    if not getattr(request, "sign_in_csrf_checked", False):
        raise ValueError("Sign-in requires CSRF verification.")

    # UserInfo isn't a verified, sign-in-bound ID token. Even an opted-in
    # provider's amr check is additional to the local privileged boundary.
    privileged = (
        not participant_link and (privileged_mfa.enforcing() or method is SignInMethod.OAUTH)
        and privileged_mfa.privileged(user)
    )
    challenge_oauth = method is SignInMethod.OAUTH and privileged and not second_step
    if (local_mfa is mfa.LocalMfa.CHECK or challenge_oauth) and mfa.requires_challenge(user):
        challenge_origin = participant_link if challenge_participant_link is None else challenge_participant_link
        return Response({
            "mfa_required": True,
            "mfa_token": mfa.issue_challenge(
                user, participant_link=challenge_origin,
                password_recovery=password_recovery, method=method,
            ),
            "methods": mfa.challenge_methods(user),
        })

    metadata = {"method": method}
    if second_step:
        first_factor_type = "participant_link" if password_recovery else method
        metadata = {
            "method": f"{first_factor_type}+totp" if local_mfa is mfa.LocalMfa.TOTP else local_mfa,
            "first_factor": method,
            "second_factor": local_mfa,
        }

    display = user.email or user.username
    # Skip a savepoint so issuance failure aborts the enclosing transaction.
    with transaction.atomic(savepoint=False):
        if password_recovery:
            magic_links.retire_pending_password(user)
        verified = method is SignInMethod.PASSKEY or (
            second_step and method in {SignInMethod.PASSWORD, SignInMethod.OAUTH}
        )
        setup_until = None
        if privileged and privileged_mfa.enforcing() and (user.must_change_password or not verified):
            setup_until = int((timezone.now() + privileged_mfa.SETUP_WINDOW).timestamp())
            metadata["privileged_setup"] = True
        # A session obtained with a temporary password must not outlive it.
        # Other credentials (including verified email) remain recovery routes.
        deadline = user.temporary_password_expires_at if method is SignInMethod.PASSWORD else None
        tokens = make_jwt_for_user(
            user, request=request, participant_link=participant_link, password_recovery=password_recovery,
            setup_until=deadline.timestamp() if deadline else None,
            independent_setup=method in {SignInMethod.PASSKEY, SignInMethod.OAUTH, SignInMethod.EMAIL_VERIFICATION},
            mfa_verified=verified, mfa_setup_until=setup_until,
            initial_setup=(
                user.must_change_password and method in {SignInMethod.EMAIL_VERIFICATION, SignInMethod.PASSWORD}
            ) or (
                method is SignInMethod.EMAIL_VERIFICATION and not user.has_usable_password()
                and not user.social_accounts.exists() and not mfa.has_any_factor(user)
            ),
        )
        response = Response({"detail": "Login successful."} if success_body is None else success_body)
        response["X-OpenZEV-Session"] = str(request.browser_session.handle)
        record_login(user)
        record_audit_event(
            request=request,
            source=LINK_SOURCES.get(method),
            action_category=AuditActionCategory.AUTH,
            action_type="auth.login",
            target_type="accounts.User",
            target=user,
            target_id=str(user.pk),
            target_display=display,
            summary=f"Login succeeded for {display}.",
            user=user,
            metadata=metadata,
        )
        # JWT sign-in does not call Django's login(). Rotate here, never on
        # a pending challenge or routine cookie refresh.
        rotate_token(request)
        set_auth_cookies(request, response, access=tokens["access"], refresh=tokens["refresh"])
        if read_cookie(request, ADMIN_REFRESH_COOKIE) or read_cookie(request, ADMIN_ACCESS_COOKIE):
            clear_auth_cookies(response, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE)
    return response
