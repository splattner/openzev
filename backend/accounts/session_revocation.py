"""Account revocation and individual login lifetime enforcement (ADRs 0022, 0078)."""

from datetime import timedelta
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken

from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event_best_effort

from .cookies import set_auth_cookies
from . import privileged_mfa
from .jwt_utils import (
    IMPERSONATOR_SESSION_CLAIM, INDEPENDENT_SETUP_CLAIM, MFA_SETUP_CLAIM, MFA_VERIFIED_CLAIM,
    SESSION_CLAIM, SESSION_ID_CLAIM, SETUP_DEADLINE_CLAIM, add_custom_claims, impersonator_of,
    is_participant_link_session, make_jwt_for_user, refresh_digest, setup_expiry, token_pair,
)
from .models import BrowserSession, OAuthExchangeCode, User


class RefreshConflict(TokenError):
    """Another tab just consumed this refresh. Never overwrite its cookies."""


class SessionChanged(TokenError):
    """Cookies now belong to a different sign-in than the requesting page."""


def matches_page(request, session):
    expected = request.headers.get("X-OpenZEV-Session")
    return expected is None or expected == str(session.handle)


def locked_users(token, *extra):
    """Always lock both sides of impersonation in the same order before session rows."""
    ids = [token[jwt_settings.USER_ID_CLAIM], impersonator_of(token), *extra]
    return {str(user.pk): user for user in User.objects.locked().filter(pk__in=ids).order_by("pk")}


def valid_parent(session, now):
    if not session.parent_id:
        return True
    parent = session.parent
    issuer = parent.user
    return (
        parent.deadline > now and not parent.parent_id and issuer.is_active and issuer.is_admin
        and not issuer.must_change_password and issuer.session_version == parent.version
    )


def live_session(token, user, *, lock=False, check_refresh=True):
    """Check *both* JWT transports and recheck after lock waits, including exp."""
    if (not user or not user.is_active or not hasattr(token, "get")
            or str(token.get(jwt_settings.USER_ID_CLAIM)) != str(user.pk)
            or token.get(SESSION_CLAIM) != user.session_version):
        return None
    try:
        sid = UUID(str(token.get(SESSION_ID_CLAIM)))
    except ValueError:
        return None
    rows = BrowserSession.objects.filter(pk=sid, user=user, version=user.session_version)
    # Lock a plain row on all databases. A nullable parent join cannot be
    # locked on PostgreSQL, and not every backend supports FOR UPDATE OF.
    session = rows.select_for_update().first() if lock else rows.select_related("parent__user").first()
    now = timezone.now()
    if not session or session.deadline <= now or token.get("exp", 0) <= now.timestamp():
        return None
    if setup_expiry(user, token, session.deadline) <= now:
        return None
    if token.get(SETUP_DEADLINE_CLAIM) is not None and not user.must_change_password:
        return None
    issuer = impersonator_of(token)
    if session.parent_id:
        if (privileged_mfa.enforcing() and not privileged_mfa.verified(token)):
            return None
        if (user.is_admin or not valid_parent(session, now) or issuer != session.parent.user_id
                or token.get(IMPERSONATOR_SESSION_CLAIM) != session.parent.version):
            return None
    elif issuer:
        return None
    if is_participant_link_session(token):
        from zev.services import requires_independent_login

        if requires_independent_login(user):
            return None
    if check_refresh and isinstance(token, RefreshToken) and refresh_digest(token) != session.refresh_digest:
        return None
    return session


def is_session_current(token, user) -> bool:
    return live_session(token, user) is not None


def rotate_refresh(raw, *, request=None, expected_parent=None):
    """Consume exactly one refresh generation under lock. Caller holds a transaction.

    Catch TokenError *inside* the caller's transaction so retirement commits.
    """
    token = RefreshToken(raw)
    # A parked cookie may only affect the exact admin login that issued
    # this child, including when handling a retired refresh generation.
    if expected_parent is not None and (
        str(token.get(jwt_settings.USER_ID_CLAIM)) != str(expected_parent.user_id)
        or (privileged_mfa.enforcing() and not privileged_mfa.verified(token))
        or impersonator_of(token) or token.get(SESSION_ID_CLAIM) != str(expected_parent.pk)
    ):
        raise TokenError("Invalid parked session.")
    user = locked_users(token).get(str(token[jwt_settings.USER_ID_CLAIM]))
    session = live_session(token, user, lock=True, check_refresh=False)
    if session is None:
        raise TokenError("Session has been signed out.")
    if request is not None and not matches_page(request, session):
        raise SessionChanged()
    if expected_parent is not None and (not user.is_admin or user.must_change_password or session.parent_id):
        raise TokenError("Invalid parked session.")

    digest = refresh_digest(token)
    now = timezone.now()
    if digest != session.refresh_digest:
        if (session.rotated_at and now - session.rotated_at < timedelta(seconds=10)
                and digest == session.previous_digest):
            raise RefreshConflict()
        # Suspected reuse outside the collision window ends this login alone.
        session.delete()
        record_audit_event_best_effort(
            request=request, action_category=AuditActionCategory.AUTH, action_type="auth.refresh.reuse",
            target_type="accounts.User", target=user, target_id=str(user.pk), user=user,
            summary="Suspected refresh reuse ended a browser session.", status=AuditEventStatus.DENIED,
            metadata={"impersonated_by": impersonator_of(token)} if impersonator_of(token) else {},
        )
        raise TokenError("Retired refresh token.")

    token.set_jti()
    token.set_iat()
    token.set_exp()
    add_custom_claims(token, user)
    session.previous_digest = digest
    session.refresh_digest = refresh_digest(token)
    session.rotated_at = now
    session.save(update_fields=["previous_digest", "refresh_digest", "rotated_at"])
    return token_pair(token, setup_expiry(user, token, session.expires_at))


def lock_current_session(request):
    """Recheck authentication under the user lock; caller must hold a transaction."""
    if not hasattr(request.auth, "get") or not request.auth.get(SESSION_ID_CLAIM):
        raise AuthenticationFailed("This session has been signed out.")
    user = locked_users(request.auth).get(str(request.user.pk))
    session = live_session(request.auth, user, lock=True)
    if not session:
        raise AuthenticationFailed("This session has been signed out.")
    request.browser_session = session
    privileged_mfa.enforce(request, user, request.auth)
    return user


@transaction.atomic
def revoke_sessions(user) -> None:
    """Invalidate every token and pending OAuth code, independently of API keys."""
    type(user).objects.filter(pk=user.pk).update(session_version=F("session_version") + 1)
    OAuthExchangeCode.objects.filter(user=user).delete()
    BrowserSession.objects.filter(user=user).delete()
    user.refresh_from_db(fields=["session_version"])


def keep_current_session(request, response, user) -> None:
    """Replace the locked login after a version bump, preserving its original limits."""
    session = request.browser_session
    if session.deadline <= timezone.now() or session.parent_id:
        raise AuthenticationFailed("This session has been signed out.")
    token = request.auth
    tokens = make_jwt_for_user(
        user, replacing=session, participant_link=is_participant_link_session(token),
        mfa_verified=token.get(MFA_VERIFIED_CLAIM) is True,
        mfa_setup_until=token.get(MFA_SETUP_CLAIM),
        setup_until=token.get(SETUP_DEADLINE_CLAIM) if user.must_change_password else None,
        independent_setup=token.get(INDEPENDENT_SETUP_CLAIM) is True,
    )
    set_auth_cookies(request, response, **tokens)
