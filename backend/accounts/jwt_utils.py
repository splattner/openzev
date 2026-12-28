from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth.models import update_last_login
from django.utils import timezone
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

#: Claim carrying ``User.session_version`` at the moment the token was issued.
#: A token whose value no longer matches the account's is a signed-out session
#: (see ``accounts.session_revocation`` and ADR 0022).
SESSION_CLAIM = "sv"
SETUP_DEADLINE_CLAIM = "setup_until"
INDEPENDENT_SETUP_CLAIM = "independent_setup"

IMPERSONATOR_CLAIM = "impersonated_by"
IMPERSONATOR_SESSION_CLAIM = "impersonator_sv"
MFA_VERIFIED_CLAIM = "mfa_verified"
MFA_SETUP_CLAIM = "mfa_setup_until"
SOURCE_CLAIM = "src"
PARTICIPANT_LINK_SOURCE = "participant_link"
INITIAL_SETUP_CLAIM = "initial_setup_until"
PASSWORD_RECOVERY_CLAIM = "password_recovery_until"
PASSWORD_RECOVERY_WINDOW = timedelta(minutes=15)


def make_jwt_for_user(
    user, *, impersonator: tuple[int, int] | None = None, participant_link: bool = False, password_recovery: bool = False,
    setup_until: float | None = None, independent_setup: bool = False,
    mfa_verified: bool = False, mfa_setup_until: int | None = None,
    initial_setup: bool = False,
) -> dict:
    refresh = RefreshToken.for_user(user)
    add_custom_claims(refresh, user)
    if setup_until is not None:
        refresh[SETUP_DEADLINE_CLAIM] = setup_until
    if independent_setup and user.must_change_password:
        refresh[INDEPENDENT_SETUP_CLAIM] = True
    if initial_setup and impersonator is None:
        refresh[INITIAL_SETUP_CLAIM] = int((timezone.now() + PASSWORD_RECOVERY_WINDOW).timestamp())
    if participant_link:
        refresh[SOURCE_CLAIM] = PARTICIPANT_LINK_SOURCE
    elif mfa_verified:
        refresh[MFA_VERIFIED_CLAIM] = True
    if mfa_setup_until is not None and not impersonator and not participant_link:
        refresh[MFA_SETUP_CLAIM] = mfa_setup_until
    # Impersonation cannot authorize password recovery.
    if impersonator is not None:
        refresh[IMPERSONATOR_CLAIM], refresh[IMPERSONATOR_SESSION_CLAIM] = impersonator
    elif password_recovery:
        refresh[PASSWORD_RECOVERY_CLAIM] = int((timezone.now() + PASSWORD_RECOVERY_WINDOW).timestamp())
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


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
