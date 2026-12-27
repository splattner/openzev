"""Second-factor challenge issuing/resolution, shared across every login door.

Kept separate from ``models.py`` and ``views.py`` for the same reason
``mfa_crypto.py`` and ``api_keys.py`` are: one place for a security-sensitive
mechanism used by several call sites, rather than duplicated per view.

See ``docs/specs/2026-09-two-factor-authentication.md`` §5.1 and §5.4.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Literal

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.db import transaction
from django.utils import timezone

from .models import AppSettings, MfaRecoveryCode, TotpDevice, User

MFA_CHALLENGE_SALT = "accounts.mfa.challenge"

# How long a password-verified-but-not-yet-challenged login has to complete
# the second step. Not configurable via settings, like MAGIC_LINK_LIFETIME —
# no deployment has asked to tune this, and a fixed value is one less thing
# to get wrong.
MFA_CHALLENGE_TTL = timedelta(minutes=5)

# RFC 8176 "Authentication Method Reference Values" entries that indicate a
# second factor was actually used. "pwd" (password alone) deliberately does
# NOT satisfy door 4's require_mfa_claim check — an IdP naming only "pwd" in
# amr is telling us exactly what local password-only login already provides.
OAUTH_MFA_AMR_VALUES = {"mfa", "otp", "hwk", "swk", "sms", "face", "fpt", "iris", "vbm", "wia"}


class MfaChallengeError(Exception):
    """The challenge token is malformed, expired, or names a user that no
    longer exists. Callers respond with a generic 400 either way — see
    CustomTokenObtainPairView's own philosophy of not distinguishing failure
    reasons to the caller, only internally (in the audit reason)."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class MfaChallenge:
    user: User
    participant_link: bool
    password_recovery: bool
    method: str | None


class LocalMfa(StrEnum):
    CHECK = "check"
    NOT_REQUIRED = "not_required"
    TOTP = "totp"
    RECOVERY_CODE = "recovery_code"


def issue_challenge(
    user: User,
    *,
    participant_link: bool = False,
    password_recovery: bool = False,
    method: str | None = None,
) -> str:
    """Sign the user/session for MFA_CHALLENGE_TTL.

    Authentication classes do not accept this TimestampSigner format as a JWT.
    """
    signer = signing.TimestampSigner(salt=MFA_CHALLENGE_SALT)
    return signer.sign_object({
        "user": user.pk, "sv": user.session_version, "participant_link": participant_link,
        "password_recovery": password_recovery, "method": method,
        "must_change_password": user.must_change_password,
    })


def _challenge_payload(token: object) -> dict:
    if not isinstance(token, str):
        raise MfaChallengeError("invalid_challenge")
    signer = signing.TimestampSigner(salt=MFA_CHALLENGE_SALT)
    try:
        return signer.unsign_object(token, max_age=MFA_CHALLENGE_TTL)
    except signing.SignatureExpired:
        raise MfaChallengeError("expired_challenge") from None
    except (signing.BadSignature, ValueError, TypeError):
        raise MfaChallengeError("invalid_challenge") from None


def resolve_challenge(token: object, *, lock: bool = False) -> MfaChallenge:
    """Resolve the signed sign-in context. Locking requires an outer transaction."""
    payload = _challenge_payload(token)
    try:
        users = User.objects.locked() if lock else User.objects.all()
        user = users.get(pk=payload["user"], is_active=True)
        if lock:
            # Recheck expiry after waiting for the user lock.
            payload = _challenge_payload(token)
        # Check before spending a recovery code. A link challenge has its
        # own proof and can still retire an expired temporary password.
        if (payload.get("method") in (None, "password") and not payload.get("password_recovery")
                and user.temporary_password_expired):
            raise MfaChallengeError("expired_challenge")
        if "must_change_password" in payload:
            if payload["must_change_password"] is not user.must_change_password:
                raise MfaChallengeError("invalid_challenge")
        elif payload.get("method") in (None, "password") and not payload.get("password_recovery"):
            # Legacy password challenges are safe only for settled ordinary accounts.
            from .privileged_mfa import privileged

            if user.must_change_password or privileged(user):
                raise MfaChallengeError("invalid_challenge")
        if payload["sv"] != user.session_version:
            raise MfaChallengeError("invalid_challenge")
        return MfaChallenge(
            user=user,
            participant_link=payload.get("participant_link", False),
            password_recovery=payload.get("password_recovery", False),
            method=payload.get("method"),
        )
    except (User.DoesNotExist, ValueError, TypeError, KeyError):
        raise MfaChallengeError("invalid_challenge") from None


def has_totp(user: User) -> bool:
    """Whether ``user`` has a confirmed authenticator-app device."""
    # A query, not ``user.totp_device``: that reverse accessor caches on the
    # instance, so right after a device is deleted it would still report one.
    return TotpDevice.objects.filter(user=user, confirmed_at__isnull=False).exists()


def has_any_factor(user: User) -> bool:
    """Whether ``user`` has any registered factor — an active TOTP device or
    at least one passkey. Both what the enrolment policy is satisfied by and
    what makes a session-minting request other than a passkey sign-in ask for
    a second step (``requires_challenge``)."""
    return has_totp(user) or user.webauthn_credentials.exists()


def requires_challenge(user: User) -> bool:
    """Whether a password, magic-link or onboarding-link login for ``user``
    must be completed with a second step before it mints a session.

    True for any account with a factor — a passkey included. A passkey signs
    in on its own (ADR 0020), but that is a separate, passwordless route; an
    account that has one must not leave its *password* as a weaker way in,
    or enrolling protects nothing against a stolen password.
    """
    return has_any_factor(user)


def challenge_methods(user: User) -> list[str]:
    """What the second step will accept: a TOTP code when the account has an
    authenticator app, and a recovery code always (every factor earns a set —
    see ``issue_recovery_codes``). A passkey-only account is therefore asked
    for a recovery code, or can simply use its passkey instead."""
    return ["totp", "recovery_code"] if has_totp(user) else ["recovery_code"]


def grace_deadline(user: User, *, app_settings: AppSettings | None = None):
    """When enrolment stops being optional for ``user``, or ``None`` if no
    policy applies to them.

    Runs from the later of the account's creation and the last policy change,
    so switching the requirement on never locks out an account that already
    existed — the failure mode this deadline exists to prevent.
    """
    app_settings = app_settings or AppSettings.load()
    if not app_settings.mfa_required:
        return None
    since = max(t for t in (user.date_joined, app_settings.mfa_policy_changed_at) if t is not None)
    return since + timedelta(days=app_settings.mfa_grace_period_days)


def compliance_status(user: User, *, app_settings: AppSettings, has_factor: bool, privileged=False) -> dict | None:
    """Project the earliest applicable deadline without per-account queries.

    The optional enrolment write gate uses just the instance policy. The two
    status views include privileged access, whose authentication gate runs
    independently and may be immediate (no scheduled deadline).
    """
    deadline = grace_deadline(user, app_settings=app_settings)
    if privileged:
        cutover = settings.PRIVILEGED_MFA_ENFORCE_AT
        if cutover is None or deadline is None or cutover < deadline:
            deadline = cutover
    elif deadline is None:
        return None
    if has_factor:
        compliance = "compliant"
    elif deadline is not None and timezone.now() < deadline:
        compliance = "grace"
    else:
        compliance = "overdue"
    return {"status": compliance, "deadline": deadline.isoformat() if deadline else None}


def removal_blocked(user: User, *, leaving: int) -> bool:
    """Whether dropping a factor must be refused: the policy requires one
    from this user and ``leaving`` factors would remain (zero means none).

    Refused regardless of the grace period — the grace period is for people
    who have not enrolled yet, not a way back out once they have.
    """
    from . import privileged_mfa

    return leaving == 0 and (
        AppSettings.load().mfa_required or privileged_mfa.privileged(user)
    )


def factor_count(user: User) -> int:
    """How many factors the user has: one for an active TOTP device plus one
    per passkey. Only used to reason about what a removal would leave."""
    return int(has_totp(user)) + user.webauthn_credentials.count()


def finish_factor_removal(user: User, response) -> None:
    """Retire proof when the final factor goes, under the same account lock."""
    if not has_any_factor(user):
        from .cookies import clear_auth_cookies
        from .privileged_mfa import revoke_verified_keys
        from .session_revocation import revoke_sessions

        MfaRecoveryCode.objects.filter(user=user).delete()
        revoke_verified_keys(user)
        revoke_sessions(user)
        clear_auth_cookies(response)
        response["X-OpenZEV-Session-Ended"] = "true"


RECOVERY_CODE_COUNT = 10


def consume_recovery_code(user: User, code: str) -> bool:
    """Spend a normalized code. New codes select exactly one password hash."""
    if re.fullmatch(r"[0-9]{2}[0-9a-f]{18}", code):
        slot = int(code[:2])
        if not 1 <= slot <= RECOVERY_CODE_COUNT:
            return False
        secret = code
    elif re.fullmatch(r"[0-9a-f]{10}", code):
        # Legacy codes have no slot prefix. Match the digest wrapped in 0034.
        slot = 0
        secret = hashlib.sha256(code.encode("ascii")).hexdigest()
    else:
        return False

    with transaction.atomic():
        unused = MfaRecoveryCode.objects.filter(user=user, slot=slot, used_at__isnull=True)
        for candidate in unused.select_for_update()[:RECOVERY_CODE_COUNT]:
            if check_password(secret, candidate.code_hash):
                return unused.filter(pk=candidate.pk).update(used_at=timezone.now(), code_hash="") == 1
    return False


def verify_mfa_code(
    user: User, raw_code: str,
) -> tuple[bool, Literal[LocalMfa.TOTP, LocalMfa.RECOVERY_CODE] | None, str | None]:
    """Check a code submitted to complete a challenge.

    Returns ``(success, method, failure_reason)``: on success ``method`` is
    ``"totp"`` or ``"recovery_code"`` and ``failure_reason`` is ``None``; on
    failure ``method`` is ``None`` and ``failure_reason`` is
    ``"invalid_code"``, ``"replayed_code"`` or one of
    ``mfa_crypto.KEY_FAILURE_REASONS``.

    Six digits select TOTP. Accept either generation of recovery code
    with or without the displayed separators.
    """
    if not raw_code or len(raw_code) > 64:
        return False, None, "invalid_code"
    code = raw_code.strip().replace("-", "").replace(" ", "").lower()

    if code.isascii() and code.isdigit() and len(code) == 6:
        device = getattr(user, "totp_device", None)
        if device is None or not device.is_active:
            return False, None, "invalid_code"
        ok, reason = device.check_code(code)
        if ok:
            return True, LocalMfa.TOTP, None
        return False, None, reason

    if code.isascii() and consume_recovery_code(user, code):
        return True, LocalMfa.RECOVERY_CODE, None
    return False, None, "invalid_code"


@transaction.atomic
def issue_recovery_codes(user: User, *, participant_link: bool = False) -> list[str]:
    """Replace ``user``'s recovery codes with a fresh set of
    ``RECOVERY_CODE_COUNT``, returned in plaintext — the only time they ever
    are. Used both at first confirmation and at explicit regeneration; either
    way, an old printout must stop working."""
    # Serialize even the first issue, when there are no code rows to lock.
    User.objects.locked().get(pk=user.pk)
    codes = []
    rows = []
    for slot in range(1, RECOVERY_CODE_COUNT + 1):
        # Two public slot digits followed by 72 random bits.
        raw = f"{slot:02d}{secrets.token_hex(9)}"
        rows.append(MfaRecoveryCode(
            user=user, slot=slot, code_hash=make_password(raw), from_participant_link=participant_link,
        ))
        codes.append("-".join(raw[i:i + 5] for i in range(0, len(raw), 5)))
    MfaRecoveryCode.objects.filter(user=user).delete()
    MfaRecoveryCode.objects.bulk_create(rows)
    return codes


def totp_qr_svg(provisioning_uri: str) -> str:
    """An inline SVG QR encoding an otpauth:// URI, matching how
    invoices.access_tokens.qr_svg renders the QR-Rechnung: no raster weight,
    scales crisply, and never touches a third-party QR-rendering service —
    which matters here more than for a printed invoice, since this SVG
    briefly represents the shared secret itself."""
    import io

    import qrcode
    import qrcode.image.svg

    img = qrcode.make(
        provisioning_uri,
        image_factory=qrcode.image.svg.SvgPathImage,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def amr_satisfies_mfa(amr_claim) -> bool:
    """Whether an OIDC ``amr`` claim names a second-factor method.

    ``amr`` is conventionally a list of strings, but tolerate a single
    string (some providers send a space-separated string instead of a JSON
    array) rather than rejecting a provider that satisfies the OIDC spirit
    but not this project's assumed shape.
    """
    if isinstance(amr_claim, str):
        values = amr_claim.split()
    elif isinstance(amr_claim, (list, tuple)):
        values = [str(v) for v in amr_claim]
    else:
        values = []
    return bool(OAUTH_MFA_AMR_VALUES.intersection(values))
