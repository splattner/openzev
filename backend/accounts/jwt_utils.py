import hashlib

from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.utils import timezone
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

#: Claim carrying ``User.session_version`` at the moment the token was issued.
#: A token whose value no longer matches the account's is a signed-out session
#: (see ``accounts.session_revocation`` and ADR 0022).
SESSION_CLAIM = "sv"
SESSION_ID_CLAIM = "sid"
IMPERSONATOR_SESSION_CLAIM = "impersonator_sv"
MFA_VERIFIED_CLAIM = "mfa_verified"
MFA_SETUP_CLAIM = "mfa_setup_until"
SETUP_DEADLINE_CLAIM = "setup_until"
INDEPENDENT_SETUP_CLAIM = "independent_setup"

IMPERSONATOR_CLAIM = "impersonated_by"
SOURCE_CLAIM = "src"
PARTICIPANT_LINK_SOURCE = "participant_link"
INITIAL_SETUP_CLAIM = "initial_setup_until"
PASSWORD_RECOVERY_CLAIM = "password_recovery_until"
PASSWORD_RECOVERY_WINDOW = timedelta(minutes=15)


def refresh_digest(token):
    return hashlib.sha256(token[api_settings.JTI_CLAIM].encode()).hexdigest()


def device_family(request):
    """Coarse, untrusted display hint. Never store raw agents, versions or IPs."""
    agent = request.headers.get("User-Agent", "")[:512] if request else ""
    for marker, family in (("Edg/", "Edge"), ("EdgA/", "Edge"), ("EdgiOS/", "Edge"),
                           ("Firefox/", "Firefox"), ("FxiOS/", "Firefox"),
                           ("Chrome/", "Chrome"), ("CriOS/", "Chrome"), ("Safari/", "Safari")):
        if marker in agent:
            return family
    return ""


def setup_expiry(user, token, deadline):
    for claim in (SETUP_DEADLINE_CLAIM, MFA_SETUP_CLAIM):
        if token.get(claim) is not None:
            deadline = min(deadline, datetime.fromtimestamp(token[claim], tz=dt_timezone.utc))
    initial = getattr(user, "temporary_password_expires_at", None)
    if initial is not None and user.must_change_password and not token.get(INDEPENDENT_SETUP_CLAIM):
        deadline = min(deadline, initial)
    return deadline


def token_pair(refresh, expires_at):
    refresh["exp"] = min(refresh["exp"], int(expires_at.timestamp()))
    access = refresh.access_token
    access["exp"] = min(access["exp"], refresh["exp"])
    return {"access": str(access), "refresh": str(refresh)}


def make_jwt_for_user(
    user, *, request=None, parent=None, replacing=None, participant_link: bool = False,
    password_recovery: bool = False, mfa_verified=False, mfa_setup_until=None,
    setup_until=None, initial_setup_until=None, independent_setup=False,
    initial_setup: bool = False,
) -> dict:
    from .models import BrowserSession

    now = timezone.now()
    refresh = RefreshToken.for_user(user)
    add_custom_claims(refresh, user)
    if initial_setup and parent is None:
        refresh[INITIAL_SETUP_CLAIM] = int((now + PASSWORD_RECOVERY_WINDOW).timestamp())
    if participant_link:
        refresh[SOURCE_CLAIM] = PARTICIPANT_LINK_SOURCE
    elif mfa_verified:
        refresh[MFA_VERIFIED_CLAIM] = True
    if parent:
        refresh[IMPERSONATOR_CLAIM] = parent.user_id
        refresh[IMPERSONATOR_SESSION_CLAIM] = parent.version
    elif password_recovery:
        refresh[PASSWORD_RECOVERY_CLAIM] = int((now + PASSWORD_RECOVERY_WINDOW).timestamp())
    limits = [value for value in (setup_until, initial_setup_until) if value is not None]
    if limits:
        refresh[SETUP_DEADLINE_CLAIM] = min(limits)
    if independent_setup and user.must_change_password:
        refresh[INDEPENDENT_SETUP_CLAIM] = True
    if mfa_setup_until is not None and not parent and not participant_link:
        refresh[MFA_SETUP_CLAIM] = mfa_setup_until

    expires_at = replacing.expires_at if replacing else now + settings.BROWSER_SESSION_ABSOLUTE
    # Parked credentials age normally. The child cannot extend their remaining window.
    if parent:
        expires_at = min(expires_at, parent.deadline)
    session = BrowserSession(
        user=user, version=user.session_version, parent=parent,
        started_at=replacing.started_at if replacing else now,
        last_active_at=replacing.last_active_at if replacing else now,
        expires_at=setup_expiry(user, refresh, expires_at),
        device=replacing.device if replacing else device_family(request),
        refresh_digest=refresh_digest(refresh),
    )
    if replacing:
        session.handle = replacing.handle
    session.save(force_insert=True)
    if request is not None:
        request.browser_session = session
    refresh[SESSION_ID_CLAIM] = str(session.pk)
    return token_pair(refresh, session.expires_at)


def has_initial_setup(token):
    return isinstance(token, AccessToken) and token.get(INITIAL_SETUP_CLAIM, 0) > timezone.now().timestamp()


def is_participant_link_session(token) -> bool:
    return hasattr(token, "get") and token.get(SOURCE_CLAIM) == PARTICIPANT_LINK_SOURCE


def password_recovery_deadline(token, user):
    """Live link-login permission for this account and session, or None."""
    from zev.services import requires_independent_login

    if not isinstance(token, AccessToken) or impersonator_of(token):
        return None
    deadline = token.get(PASSWORD_RECOVERY_CLAIM)
    if not isinstance(deadline, int) or deadline <= timezone.now().timestamp():
        return None
    if (str(token.get(api_settings.USER_ID_CLAIM)) != str(user.pk)
            or token.get(SESSION_CLAIM) != user.session_version
            or not user.is_active or requires_independent_login(user)):
        return None
    return datetime.fromtimestamp(deadline, tz=dt_timezone.utc)


def add_custom_claims(token, user) -> None:
    token["role"] = user.role
    token["email"] = user.email
    token["full_name"] = user.get_full_name()
    token["must_change_password"] = user.must_change_password
    token[SESSION_CLAIM] = user.session_version


def impersonator_of(token) -> int | None:
    """The admin behind an impersonation session, or ``None``.

    ``request.auth`` is a validated JWT for browser sessions but an ``ApiKey``
    for scripts, which carry no such claim — hence the ``hasattr`` guard.
    """
    if token is None or not hasattr(token, "get"):
        return None
    return token.get(IMPERSONATOR_CLAIM) or None


def record_login(user) -> None:
    """Stamp last_login after authentication, excluding renewal and impersonation."""
    update_last_login(None, user)
