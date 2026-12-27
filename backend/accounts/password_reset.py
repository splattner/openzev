"""Single-use password reset links (community and access spec §5.6d).

The signature binds a link to the email, password hash and session version.
Changing any of them invalidates it without a token table. Resetting a password
starts no session, so the next sign-in still requires any configured second factor.
"""

from django.core import signing
from django.utils.crypto import salted_hmac

from .models import User

SALT = "accounts.password-reset"
LIFETIME_SECONDS = 60 * 60


class PasswordResetError(Exception):
    """The token is not usable. One type on purpose: the response must not say
    which of the reasons applied."""


def can_reset(user: User | None) -> bool:
    """Allow active accounts with a password or an independent sign-in requirement.

    An invitee may activate their account and leave before choosing a password.
    Participants without independent access or a password use sign-in links.
    """
    from zev.services import requires_independent_login

    if user is None or not user.is_active or not user.email:
        return False
    return user.has_usable_password() or requires_independent_login(user)


def _state_fingerprint(user: User) -> str:
    """Bind reset tokens to the account's email, password hash and session version."""
    return salted_hmac(SALT, f"{user.pk}\x00{user.email}\x00{user.password}\x00{user.session_version}").hexdigest()[:16]


def issue_token(user: User) -> str:
    return signing.dumps({"u": user.pk, "f": _state_fingerprint(user)}, salt=SALT, compress=True)


def resolve_token(token: str, *, user: User | None = None) -> User:
    """Check the signature, expiry, account eligibility and current state.

    Pass the locked user to revalidate after a lock wait.
    """
    try:
        data = signing.loads(token, salt=SALT, max_age=LIFETIME_SECONDS)
        user_id, fingerprint = data["u"], data["f"]
    except (signing.BadSignature, KeyError, TypeError, UnicodeError):
        raise PasswordResetError from None

    if user is None:
        user = User.objects.filter(pk=user_id).first()
    if not can_reset(user) or user.pk != user_id or _state_fingerprint(user) != fingerprint:
        raise PasswordResetError
    return user
