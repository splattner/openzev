"""Change the sign-in address (community and access spec §5.6a).

A stolen session alone must not let someone redirect sign-in links. Require
the current password, verify the new address and notify the old one. Validate
the signed, expiring link against current account state. A successful change,
a password change or a conflicting claim on the address invalidates it.
"""

from django.core import signing
from django.utils.crypto import salted_hmac

from .models import User

SALT = "accounts.email-change"
LIFETIME_SECONDS = 24 * 60 * 60


class EmailChangeError(Exception):
    """The token is not usable. One type on purpose: the response must not say
    which of the reasons applied."""


def _state_fingerprint(user: User) -> str:
    """Stands for "the account as it was when the link was issued": its current
    address and password hash. Either changing makes the fingerprint differ,
    which is what makes a link single-use and mortal; folding both into one short
    value keeps the emailed URL short.

    A keyed MAC (``salted_hmac``, as in Django's own password-reset tokens) rather
    than a bare hash of the stored password hash: nothing can be recomputed from a
    leaked token without the server's secret key.
    """
    return salted_hmac(SALT, f"{user.pk}\x00{user.email}\x00{user.password}").hexdigest()[:16]


ADDRESS_IN_USE_MESSAGE = "An account with this email address already exists."


def address_in_use(email: str, *, excluding: User | None = None) -> bool:
    """Whether another account holds ``email``; the address identifies one account."""
    accounts = User.objects.filter(email__iexact=email.strip())
    if excluding is not None:
        accounts = accounts.exclude(pk=excluding.pk)
    return accounts.exists()


def is_managed(user: User, *, has_participations: bool | None = None) -> bool:
    """Participant-only accounts use the address maintained on their participant record."""
    from zev.services import requires_independent_login

    if has_participations is None:
        has_participations = user.participations.exists()
    return has_participations and not requires_independent_login(user)


def issue_token(user: User, new_email: str) -> str:
    return signing.dumps({"u": user.pk, "n": new_email, "f": _state_fingerprint(user)}, salt=SALT, compress=True)


def resolve_token(token: str, *, user: User | None = None) -> tuple[User, str]:
    """The account and the address a valid token would move it to.

    Raises ``EmailChangeError`` for anything else: a bad or expired signature,
    a deactivated or pending account, an account whose address or password has changed
    since the token was issued, or a target address someone else now holds.
    Pass the locked user to revalidate the complete contract after a lock wait.
    """
    try:
        data = signing.loads(token, salt=SALT, max_age=LIFETIME_SECONDS)
        user_id, new, fingerprint = data["u"], data["n"], data["f"]
    except (signing.BadSignature, KeyError, TypeError, UnicodeError):
        raise EmailChangeError from None

    if user is None:
        user = User.objects.filter(pk=user_id).first()
    if (user is None or user.pk != user_id or not user.is_active
            or user.must_change_password or is_managed(user) or user.password_from_participant_link
            or _state_fingerprint(user) != fingerprint):
        raise EmailChangeError
    if address_in_use(new, excluding=user):
        raise EmailChangeError
    return user, new
