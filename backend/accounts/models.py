import logging
import re
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

from asgiref.sync import sync_to_async

import pyotp
from pyotp.utils import strings_equal

from django.contrib.auth.models import AbstractUser, UserManager
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import connection, models, transaction
from django.utils import timezone

from allocation.validity import active_during, active_on
from analytics.policy import AGGREGATE_FLOOR
from config.logging import Event
from . import mfa_crypto, stored_credentials
from .api_keys import hash_secret
from .initial_password import TEMPORARY_PASSWORD_LIFETIME

logger = logging.getLogger(__name__)


class BrowserSession(models.Model):
    """One login, regardless of token rotations. Only the separate handle leaves the server in JSON."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    handle = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey("User", on_delete=models.CASCADE, related_name="browser_sessions")
    version = models.PositiveIntegerField()
    parent = models.ForeignKey("self", on_delete=models.CASCADE, null=True, related_name="impersonations")
    started_at = models.DateTimeField()
    last_active_at = models.DateTimeField(db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    device = models.CharField(max_length=32)
    refresh_digest = models.CharField(max_length=64)
    previous_digest = models.CharField(max_length=64, blank=True)
    rotated_at = models.DateTimeField(null=True)

    @property
    def deadline(self):
        from django.conf import settings

        return min(self.expires_at, self.last_active_at + settings.BROWSER_SESSION_IDLE)


class UserRole(models.TextChoices):
    """Platform role: an administrator, or not (#761, ADR 0027).

    What an account may do in a ZEV comes from its grants and participant
    links there (``zev.access``), not from this role.
    """

    ADMIN = "admin", "Admin"
    USER = "user", "User"


class OpenZevUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # Keep Django superuser flags and openZEV role in sync.
        extra_fields.setdefault("role", UserRole.ADMIN)
        if extra_fields.get("role") != UserRole.ADMIN:
            raise ValueError("Superuser must have role='admin'.")
        # createsuperuser --noinput skips validation and interactive Django
        # allows a bypass. Passwordless bootstrap remains possible.
        if password is not None:
            validate_password(password, user=self.model(username=username, email=email or "", **extra_fields))
        return super().create_superuser(username, email=email, password=password, **extra_fields)

    def locked(self):
        """Lock user rows while allowing concurrent PostgreSQL foreign-key references."""
        return self.select_for_update(no_key=connection.features.has_select_for_no_key_update)


class User(AbstractUser):
    """Extended user model: a platform role (admin or not) plus per-ZEV access."""

    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.USER,
    )
    must_change_password = models.BooleanField(default=False)
    # Only for passwords issued at creation. Keep a single salted verifier to
    # reject reuse even after link sign-in retires the temporary login hash.
    initial_password_hash = models.CharField(max_length=128, blank=True, default="", editable=False)
    temporary_password_expires_at = models.DateTimeField(null=True, editable=False)
    # May set up a ZEV of its own through self-setup (#761). Set by
    # self-registration; not a role — what the account may do in a ZEV comes
    # from its grants (zev.access).
    may_create_zev = models.BooleanField(default=False)
    independent_login_required = models.BooleanField(default=False, editable=False)
    password_from_participant_link = models.BooleanField(default=False, editable=False)
    # The community opened by default for this user. Accounts that relate to
    # several communities can switch between them; this records the one
    # to land on, so the default does not depend on the order the list happens
    # to be collated in. ``None`` means "first managed community by name".
    preferred_zev = models.ForeignKey(
        "zev.Zev",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text="Default community (ZEV) opened for this user.",
    )
    # Bumped to sign the account out everywhere: every token carries the value
    # it was issued under and is refused once it no longer matches. See
    # ``accounts.session_revocation`` and ADR 0022.
    session_version = models.PositiveIntegerField(default=0, editable=False)
    objects = OpenZevUserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            # The address identifies the account: sign-in, OAuth matching, invitations
            # and participant links all look it up, so no two accounts may share one.
            models.UniqueConstraint(
                models.functions.Lower("email"),
                condition=~models.Q(email=""),
                name="accounts_user_email_unique_ci",
                violation_error_message="An account with this email address already exists.",
            ),
        ]

    @property
    def is_admin(self):
        return self.role == UserRole.ADMIN or self.is_superuser

    def set_unusable_password(self):
        super().set_unusable_password()
        self._unusable_password_set = True

    async def acheck_password(self, raw_password):
        return await sync_to_async(self.check_password, thread_sensitive=True)(raw_password)

    @property
    def temporary_password_expired(self):
        return (self.must_change_password and self.temporary_password_expires_at is not None
                and timezone.now() >= self.temporary_password_expires_at)

    def check_password(self, raw_password):
        # A hash upgrade must not restore a password retired during verification.
        current = True
        verified_hash = self.password

        def upgrade(password):
            nonlocal current
            if self.temporary_password_expired:
                # A rejected login must not invalidate a recovery link.
                return
            encoded = make_password(password)
            current = bool(type(self).objects.filter(pk=self.pk, password=verified_hash).update(password=encoded))
            if current:
                self.password = encoded

        return check_password(raw_password, verified_hash, upgrade) and current and not self.temporary_password_expired

    def _privilege_field(self):
        """The form field that granted independent access, for error messages."""
        return "role" if self.role == UserRole.ADMIN else "is_superuser" if self.is_superuser else "may_create_zev"

    def clean(self):
        super().clean()
        if not self._state.adding and not self.independent_login_required and (self.is_admin or self.may_create_zev):
            from zev.services import validate_account_login

            validate_account_login(self, field=self._privilege_field())

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self._state.adding and self.must_change_password and self.has_usable_password():
            self.initial_password_hash = self.password
            self.temporary_password_expires_at = timezone.now() + TEMPORARY_PASSWORD_LIFETIME
        # Profile saves must not restore retired credentials or session state.
        # Django sets _password only for an intentional set_password(), not a load.
        if kwargs.get("update_fields") is None and not self._state.adding and not kwargs.get("force_insert"):
            kwargs["update_fields"] = [
                field.name
                for field in self._meta.concrete_fields
                if not field.primary_key and field.name not in (
                    "session_version", "independent_login_required", "password", "password_from_participant_link",
                    "must_change_password", "initial_password_hash", "temporary_password_expires_at",
                )
            ]
            if self._password is not None or getattr(self, "_unusable_password_set", False):
                kwargs["update_fields"].extend(["password", "password_from_participant_link", "must_change_password"])
        if (not self._state.adding and not self.must_change_password
                and {"password", "must_change_password"}.issubset(kwargs.get("update_fields") or ())):
            self.temporary_password_expires_at = None
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"temporary_password_expires_at"}
        privilege_fields = {"role", "is_superuser", "may_create_zev"}
        update_fields = kwargs.get("update_fields")
        if not self._state.adding and self.is_admin and (
            update_fields is None or {"role", "is_superuser"}.intersection(update_fields)
        ):
            type(self).objects.locked().get(pk=self.pk)
            if self.team_memberships.exists():
                raise ValidationError({"role": "Remove this account from its teams before making it an admin."})
        if not self.independent_login_required and (self.is_admin or self.may_create_zev) and (
            self._state.adding or update_fields is None or privilege_fields.intersection(update_fields)
        ):
            if self._state.adding:
                self.independent_login_required = True
            else:
                from zev.services import protect_account_login

                with transaction.atomic():
                    locked = type(self).objects.locked().get(pk=self.pk)
                    retire_password = not locked.independent_login_required and locked.password_from_participant_link
                    if retire_password and self._password is not None:
                        raise ValidationError({"password": "Set an independent password before assigning access."})
                    protected = protect_account_login(locked, credential_field=self._privilege_field())
                    if retire_password:
                        self.password = protected.password
                        self.password_from_participant_link = protected.password_from_participant_link
                        self.must_change_password = protected.must_change_password
                    self.independent_login_required = True
                    if update_fields is not None:
                        kwargs["update_fields"] = set(update_fields) | {"independent_login_required"}
                    super().save(*args, **kwargs)
                    self._unusable_password_set = False
                return
        super().save(*args, **kwargs)
        self._unusable_password_set = False

    def __str__(self):
        return f"{self.get_full_name() or self.username} <{self.email}>"


class ApiKey(models.Model):
    """A long-lived, revocable credential a user creates for themselves.

    The key inherits its owner's role permissions; ``read_only`` narrows it to
    safe HTTP methods. Only the hash is stored — the secret is shown once at
    creation and is not retrievable afterwards.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=100, help_text="What this key is used for.")
    # Stored in clear: it identifies the key, it is not a secret. Indexed so a
    # request costs one indexed lookup rather than hashing every row.
    prefix = models.CharField(max_length=16, unique=True, db_index=True)
    hashed_key = models.CharField(max_length=64)
    issued_with_mfa = models.BooleanField(default=False, db_default=False, editable=False)
    read_only = models.BooleanField(
        default=False,
        help_text="Restrict this key to GET/HEAD/OPTIONS requests.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]
        indexes = [models.Index(fields=["user", "-created_at"], name="apikey_user_created_idx")]

    def __str__(self):
        return f"{self.name} ({self.prefix})"

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and timezone.now() >= self.expires_at

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def is_active(self) -> bool:
        return not self.is_revoked and not self.is_expired


def _issued_value(hash_field):
    """Keep a random bearer only on the issuing instance for immediate delivery.

    Django passes constructor properties through their setter. Database reads
    populate only the hash column, so they can never reconstruct the link.
    """
    def set_value(instance, value):
        setattr(instance, hash_field, hash_secret(value))
        instance._issued_value = value

    return property(lambda instance: instance._issued_value, set_value)


class EmailVerificationToken(models.Model):
    """One-time email link that activates an account and signs it in.

    ``signup``: a self-registered owner confirming their address (24 hours).
    ``invitation``: someone given access to a ZEV before they had an account
    (#761); it lives longer because nobody is waiting for it.
    """

    class Purpose(models.TextChoices):
        SIGNUP = "signup", "Signup"
        INVITATION = "invitation", "Invitation"

    LIFETIMES = {Purpose.SIGNUP: timedelta(hours=24), Purpose.INVITATION: timedelta(days=7)}

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='email_verification_tokens',
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True, editable=False)
    token = _issued_value("token_hash")
    purpose = models.CharField(max_length=20, choices=Purpose.choices, default=Purpose.SIGNUP)
    created_at = models.DateTimeField(auto_now_add=True)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def is_valid(self) -> bool:
        if self.consumed_at:
            return False
        return timezone.now() < self.created_at + self.LIFETIMES[self.purpose]


MAGIC_LINK_LIFETIME = timedelta(minutes=10)


class MagicLinkToken(models.Model):
    """A one-time, short-lived token that mints a session.

    The participant requests this sign-in link from an invoice. Its ten
    minutes run from issue, including mail delivery time.
    """

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="magic_link_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True, editable=False)
    token = _issued_value("token_hash")
    created_at = models.DateTimeField(auto_now_add=True)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def is_valid(self) -> bool:
        if self.consumed_at:
            return False
        return timezone.now() < self.created_at + MAGIC_LINK_LIFETIME


# Allow a code typed just before rollover to arrive a few seconds late
# (RFC 6238 §5.2). Never accept a future step. See the MFA spec §4.1.
TOTP_ROLLOVER_GRACE_SECONDS = 5


class TotpDevice(models.Model):
    """Each account can register one authenticator app (RFC 6238 TOTP)
    and multiple passkeys (``WebAuthnCredential``).

    Verification recomputes codes from the secret, so it needs reversible
    encryption. See ``accounts.mfa_crypto`` and ADR 0021 for key separation.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="totp_device")
    from_participant_link = models.BooleanField(default=False, editable=False)
    secret_encrypted = models.BinaryField()
    # Null until a code is verified. An unconfirmed device never gates login —
    # otherwise a user who abandons enrolment mid-flow (closed the tab before
    # scanning the QR) would be locked out of an account they never actually
    # protected.
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # The absolute TOTP step last accepted, so a valid code cannot be replayed
    # a second time during its acceptance window. Null until the first accepted
    # code. See ``verify()``.
    last_used_step = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"TOTP device for {self.user}"

    @property
    def secret(self) -> str:
        """The base32 shared secret, decrypted on access — never cached on
        the instance, so a long-lived object in memory does not hold it any
        longer than the call that needs it."""
        return mfa_crypto.decrypt_secret(bytes(self.secret_encrypted))

    def set_secret(self, value: str) -> None:
        """Encrypt and stage ``value``. Does not save — the caller decides
        the transaction boundary (enrolment also writes the confirming
        code's step and issues recovery codes in the same commit)."""
        self.secret_encrypted = mfa_crypto.encrypt_secret(value)

    @property
    def is_active(self) -> bool:
        return self.confirmed_at is not None

    def _matching_step(self, code: str) -> int | None:
        """Identify the exact step for the replay guard, using server time."""
        totp = pyotp.TOTP(self.secret)
        now = timezone.now()
        if strings_equal(code, totp.at(now)):
            return totp.timecode(now)
        if now.timestamp() % totp.interval < TOTP_ROLLOVER_GRACE_SECONDS:
            if strings_equal(code, totp.at(now, counter_offset=-1)):
                return totp.timecode(now) - 1
        return None

    def check_code(self, code: str) -> tuple[bool, str | None]:
        """Verify a TOTP code and record its step to prevent replay.

        Returns ``(True, None)`` on success, or ``(False, reason)`` with
        ``reason`` one of ``"invalid_code"`` (no accepted step
        matched), ``"replayed_code"`` (a step matched, but it was already
        accepted) or one of ``mfa_crypto.KEY_FAILURE_REASONS`` (the secret
        cannot be read, so the code was not checked) — the distinction the
        login view's audit trail needs.

        Locks this device's row for the check (mirrors the row-locking
        approach taken for invoice status transitions,
        ``2026-03-invoice-lifecycle-and-communication.md`` §5.3): two
        concurrent submissions of the same still-valid code must not both
        succeed, and a code already accepted once must not be accepted again
        even though it remains within its acceptance window for a few more seconds.
        """
        with transaction.atomic():
            locked = TotpDevice.objects.select_for_update().filter(pk=self.pk).first()
            if locked is None:
                return False, "invalid_code"
            try:
                matched_step = locked._matching_step(code)
            except mfa_crypto.MfaCryptoError as exc:
                logger.error(Event.TOTP_SECRET_UNREADABLE, extra={"error_code": exc.reason})
                return False, exc.reason
            if matched_step is None:
                return False, "invalid_code"
            if locked.last_used_step is not None and matched_step <= locked.last_used_step:
                return False, "replayed_code"
            locked.last_used_step = matched_step
            locked.save(update_fields=["last_used_step"])
        self.last_used_step = matched_step
        return True, None

    def verify(self, code: str) -> bool:
        """Convenience wrapper over ``check_code`` for callers that only
        need the boolean outcome."""
        return self.check_code(code)[0]


class MfaRecoveryCode(models.Model):
    """One of ten single-use credentials. Only the slot is public."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mfa_recovery_codes")
    from_participant_link = models.BooleanField(default=False, editable=False)
    # 1–10 select one salted password hash. Old printouts have no number
    # (slot 0) and their original digests are wrapped by the migration.
    slot = models.PositiveSmallIntegerField(editable=False)
    code_hash = models.CharField(max_length=128, editable=False)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "slot"], condition=models.Q(slot__gt=0), name="unique_user_recovery_slot",
            ),
        ]

    def __str__(self):
        return f"Recovery code for {self.user} ({'used' if self.used_at else 'unused'})"

    @property
    def is_active(self) -> bool:
        return self.used_at is None


class WebAuthnCredential(models.Model):
    """A registered passkey (WebAuthn credential).

    Many per user, deliberately — a lost phone must not be a lockout. Unlike
    ``TotpDevice`` nothing here is secret: ``public_key`` is public by
    construction, so it is stored as-is rather than encrypted.

    A user-verified passkey authenticates on its own with no password step
    (ADR 0020), which is why registration and authentication both demand
    ``userVerification: "required"``.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="webauthn_credentials")
    from_participant_link = models.BooleanField(default=False, editable=False)
    credential_id = models.BinaryField(unique=True)
    public_key = models.BinaryField()
    # Monotonic counter reported by the authenticator; a decrease signals a
    # cloned authenticator. Many platform authenticators always report 0,
    # which the WebAuthn spec permits — the check is skipped for those.
    sign_count = models.BigIntegerField(default=0)
    transports = models.JSONField(default=list, blank=True)
    aaguid = models.CharField(max_length=36, blank=True, default="")
    name = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "id"]

    def __str__(self):
        return f"Passkey {self.name or self.id} for {self.user}"


class AppSettings(models.Model):
    SHORT_DATE_DD_MM_YYYY = "dd.MM.yyyy"
    SHORT_DATE_DD_SLASH_MM_SLASH_YYYY = "dd/MM/yyyy"
    SHORT_DATE_MM_SLASH_DD_SLASH_YYYY = "MM/dd/yyyy"
    SHORT_DATE_YYYY_MM_DD = "yyyy-MM-dd"

    LONG_DATE_D_MMMM_YYYY = "d MMMM yyyy"
    LONG_DATE_D_DOT_MMMM_YYYY = "d. MMMM yyyy"
    LONG_DATE_MMMM_D_YYYY = "MMMM d, yyyy"
    LONG_DATE_YYYY_MM_DD = "yyyy-MM-dd"

    DATETIME_DD_MM_YYYY_HH_MM = "dd.MM.yyyy HH:mm"
    DATETIME_DD_SLASH_MM_SLASH_YYYY_HH_MM = "dd/MM/yyyy HH:mm"
    DATETIME_MM_SLASH_DD_SLASH_YYYY_HH_MM = "MM/dd/yyyy HH:mm"
    DATETIME_YYYY_MM_DD_HH_MM = "yyyy-MM-dd HH:mm"

    SHORT_DATE_FORMAT_CHOICES = [
        (SHORT_DATE_DD_MM_YYYY, "DD.MM.YYYY"),
        (SHORT_DATE_DD_SLASH_MM_SLASH_YYYY, "DD/MM/YYYY"),
        (SHORT_DATE_MM_SLASH_DD_SLASH_YYYY, "MM/DD/YYYY"),
        (SHORT_DATE_YYYY_MM_DD, "YYYY-MM-DD"),
    ]
    LONG_DATE_FORMAT_CHOICES = [
        (LONG_DATE_D_MMMM_YYYY, "D MMMM YYYY"),
        (LONG_DATE_D_DOT_MMMM_YYYY, "D. MMMM YYYY"),
        (LONG_DATE_MMMM_D_YYYY, "MMMM D, YYYY"),
        (LONG_DATE_YYYY_MM_DD, "YYYY-MM-DD"),
    ]
    DATETIME_FORMAT_CHOICES = [
        (DATETIME_DD_MM_YYYY_HH_MM, "DD.MM.YYYY HH:mm"),
        (DATETIME_DD_SLASH_MM_SLASH_YYYY_HH_MM, "DD/MM/YYYY HH:mm"),
        (DATETIME_MM_SLASH_DD_SLASH_YYYY_HH_MM, "MM/DD/YYYY HH:mm"),
        (DATETIME_YYYY_MM_DD_HH_MM, "YYYY-MM-DD HH:mm"),
    ]

    singleton_enforcer = models.BooleanField(default=True, unique=True, editable=False)
    date_format_short = models.CharField(
        max_length=20,
        choices=SHORT_DATE_FORMAT_CHOICES,
        default=SHORT_DATE_DD_MM_YYYY,
    )
    date_format_long = models.CharField(
        max_length=20,
        choices=LONG_DATE_FORMAT_CHOICES,
        default=LONG_DATE_D_MMMM_YYYY,
    )
    date_time_format = models.CharField(
        max_length=25,
        choices=DATETIME_FORMAT_CHOICES,
        default=DATETIME_DD_MM_YYYY_HH_MM,
    )
    # Whether every account must hold a second factor (spec
    # 2026-09-two-factor-authentication §4.4; one switch since #761, when roles
    # became per ZEV and a per-role policy had nothing left to key on). A
    # passkey or TOTP satisfies it. Enforced after ``mfa_grace_period_days`` by
    # the frontend's enrolment gate and ``authentication.enforce_mfa_enrolment``.
    mfa_required = models.BooleanField(default=False)
    mfa_grace_period_days = models.PositiveIntegerField(default=14)
    # When the policy last changed. The grace period runs from the later of
    # this and the account's creation, so an admin switching the requirement
    # on gives every existing account a full grace period
    # instead of locking out anyone whose account is older than the policy.
    mfa_policy_changed_at = models.DateTimeField(null=True, blank=True, editable=False)
    # How many participants must have shared a ZEV on every day of a range before a participant
    # may see ZEV-wide totals in the analytics dataset (SPEC-2026-analytics-dataset-api §6).
    # ``None``: the platform default (``ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE``). Never
    # below ``analytics.policy.AGGREGATE_FLOOR``, whichever way it is set.
    analytics_min_participants_for_aggregate = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(AGGREGATE_FLOOR), MaxValueValidator(100)],
        help_text="Empty: the platform default.",
    )
    map_tile_url = models.CharField(max_length=2048, blank=True, default="")
    map_tile_attribution = models.CharField(max_length=250, blank=True, default="")
    privacy_notice_en = models.TextField(max_length=4000, blank=True, default="")
    privacy_notice_de = models.TextField(max_length=4000, blank=True, default="")
    privacy_notice_fr = models.TextField(max_length=4000, blank=True, default="")
    privacy_notice_it = models.TextField(max_length=4000, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    MFA_POLICY_FIELDS = ("mfa_required", "mfa_grace_period_days")
    PRIVACY_NOTICE_FIELDS = {lang: f"privacy_notice_{lang}" for lang in ("en", "de", "fr", "it")}
    DEFAULT_MAP_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

    @staticmethod
    def validate_map_tiles(url, attribution):
        if not url and not attribution:
            return
        if not attribution.strip():
            raise ValidationError({"map_tile_attribution": "Give the tile provider's attribution."})
        # Check a concrete URL, never request it. Leaflet throws on unknown template variables.
        invalid = ValidationError({"map_tile_url": "Enter an HTTPS tile URL with {z}, {x} and {y}."})
        if not url.startswith("https://") or re.search(r'[\s\x00-\x1f\x7f\\<>"#]', url):
            raise invalid
        template = re.sub(r"^https://\{s\}\.", "https://a.", url)
        if not all(token in template for token in ("{z}", "{x}", "{y}")):
            raise invalid
        sample = re.sub(r"\{[zxyr]\}", "1", template)
        if "{" in sample or "}" in sample:
            raise invalid
        try:
            parts = urlsplit(template)
            port = parts.port
            URLValidator(schemes=["https"])(sample)
        except (ValueError, ValidationError) as exc:
            raise invalid from exc
        if port == 0 or "@" in parts.netloc or "{" in parts.netloc:
            raise invalid

    @staticmethod
    def validate_mfa_required(required):
        """Return ``required``, or raise ``ValidationError``.

        A policy that cannot be honoured must not be saveable: a requirement
        without usable ``MFA_ENCRYPTION_KEYS`` would demand a TOTP fallback the
        instance cannot provide (ADR 0021).
        """
        if required and (problem := mfa_crypto.key_problem()):
            cause = "contains a malformed key" if problem == mfa_crypto.MfaKeyInvalid.reason else "is not configured"
            raise ValidationError(f"Two-factor authentication cannot be required: MFA_ENCRYPTION_KEYS {cause}.")
        return bool(required)

    def clean(self):
        super().clean()
        self.mfa_required = self.validate_mfa_required(self.mfa_required)
        self.validate_map_tiles(self.map_tile_url, self.map_tile_attribution)

    def save(self, *args, **kwargs):
        self.pk = 1
        self.singleton_enforcer = True
        previous = AppSettings.objects.filter(pk=1).values(*self.MFA_POLICY_FIELDS).first()
        current = {field: getattr(self, field) for field in self.MFA_POLICY_FIELDS}
        if previous is not None and previous != current:
            self.mfa_policy_changed_at = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "mfa_policy_changed_at"}
        super().save(*args, **kwargs)

    @classmethod
    def load(cls, *, for_update=False):
        rows = cls.objects.select_for_update() if for_update else cls.objects
        obj, _ = rows.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Application settings"


class FeatureFlag(models.Model):
    """Persistent feature flag with code default and env-var override."""

    ZEV_SELF_REGISTRATION_ENABLED = "zev_self_registration_enabled"
    FEASIBILITY_CALCULATOR_ENABLED = "feasibility_calculator_enabled"
    PARTICIPANT_GEOCODING_ENABLED = "participant_geocoding_enabled"
    MCP_SERVER_ENABLED = "mcp_server_enabled"
    SUPPLEMENTARY_ENERGY_DATA_ENABLED = "supplementary_energy_data_enabled"
    PRICE_FEED_ENABLED = "price_feed_enabled"
    ANALYTICS_TOKENS_ENABLED = "analytics_tokens_enabled"
    LIVE_ENERGY_DATA_ENABLED = "live_energy_data_enabled"

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True, default="")
    enabled = models.BooleanField(default=False)
    follows_default = models.BooleanField(
        default=False,
        help_text=(
            "No admin has chosen a value yet: the flag takes the code default, which for a flag "
            "with a computed default (``DYNAMIC_DEFAULTS``) follows the instance's configuration. "
            "Saving a choice clears it, so an explicit \"off\" always wins."
        ),
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({'on' if self.enabled else 'off'})"

    @property
    def effective_enabled(self) -> bool:
        """What the flag resolves to for this row, as ``is_enabled`` would, without another query."""
        override = self.env_override(self.name)
        if override is not None:
            return override
        return self.default_for(self.name) if self.follows_default else self.enabled

    @property
    def controlled_by_env(self) -> bool:
        """Whether ``FEATURE_<NAME>`` decides this flag, so the stored value has no effect."""
        return self.env_override(self.name) is not None

    # ---- registry of known flags with code defaults ----

    # Map of flag name → default enabled value.
    # Register new flags here.
    DEFAULTS: dict[str, bool] = {}
    DESCRIPTIONS: dict[str, str] = {}
    # Flags whose default is computed from the instance's configuration rather than fixed.
    DYNAMIC_DEFAULTS: dict[str, Callable[[], bool]] = {}

    @classmethod
    def register(
        cls,
        name: str,
        default: bool = False,
        description: str = "",
        dynamic_default: Callable[[], bool] | None = None,
    ):
        """Register a known flag with its code default.

        ``dynamic_default`` replaces the fixed default with a function evaluated on every
        read, for as long as no admin has chosen a value for the flag.
        """
        cls.DEFAULTS[name] = default
        cls.DESCRIPTIONS[name] = description
        if dynamic_default is not None:
            cls.DYNAMIC_DEFAULTS[name] = dynamic_default

    @classmethod
    def env_override(cls, name: str) -> bool | None:
        """The ``FEATURE_<UPPER_NAME>`` environment value, or ``None`` when it is not set."""
        import os

        env_val = os.environ.get(f"FEATURE_{name.upper()}")
        return None if env_val is None else env_val.lower() in ("1", "true", "yes")

    @classmethod
    def default_for(cls, name: str) -> bool:
        compute = cls.DYNAMIC_DEFAULTS.get(name)
        return compute() if compute else cls.DEFAULTS.get(name, False)

    @classmethod
    def sync_defaults(cls):
        """Ensure every registered flag exists in the database.

        Sets the initial ``enabled`` value to the code default, then applies
        an environment-variable override if present
        (``FEATURE_<UPPER_NAME>=true|false``).
        """
        import os

        for flag_name, default_value in cls.DEFAULTS.items():
            description = cls.DESCRIPTIONS.get(flag_name, "")
            env_key = f"FEATURE_{flag_name.upper()}"
            env_val = os.environ.get(env_key)
            if env_val is not None:
                initial = env_val.lower() in ("1", "true", "yes")
            else:
                initial = default_value

            flag, created = cls.objects.get_or_create(
                name=flag_name,
                defaults={
                    "enabled": initial,
                    "description": description,
                    "follows_default": flag_name in cls.DYNAMIC_DEFAULTS,
                },
            )
            if not created and description and flag.description != description:
                flag.description = description
                flag.save(update_fields=["description"])

    @classmethod
    def is_enabled(cls, name: str) -> bool:
        """Check whether a feature flag is enabled.

        Resolution order:
        1. Environment variable ``FEATURE_<UPPER_NAME>`` (if set).
        2. Database value (if a row exists and an admin has chosen one).
        3. Code default: ``DYNAMIC_DEFAULTS`` or ``DEFAULTS``.
        4. ``False``.
        """
        override = cls.env_override(name)
        if override is not None:
            return override

        row = cls.objects.filter(name=name).values("enabled", "follows_default").first()
        if row is None or row["follows_default"]:
            return cls.default_for(name)
        return row["enabled"]


def oauth_url_has_verifier(url: str) -> bool:
    return any(key.lower() == "code_verifier" for key in parse_qs(urlsplit(url).query, keep_blank_values=True))


class OAuthProvider(models.Model):
    """Stores configuration for an external OAuth 2.0 / OIDC provider."""

    name = models.CharField(max_length=50, unique=True, help_text="Slug used in URLs (e.g. 'github', 'google').")
    display_name = models.CharField(max_length=100, help_text="Human-readable label (e.g. 'GitHub').")
    client_id = models.CharField(max_length=500)
    client_secret_encrypted = models.TextField(editable=False, blank=True)
    authorization_url = models.URLField(max_length=500, help_text="Provider authorization endpoint URL.")
    token_url = models.URLField(max_length=500, help_text="Provider token endpoint URL.")
    userinfo_url = models.URLField(max_length=500, help_text="Provider userinfo endpoint URL.")
    redirect_url = models.URLField(max_length=500, help_text="Redirect/callback URL registered in the provider app.")
    scope = models.CharField(max_length=255, default="openid email profile")
    enabled = models.BooleanField(default=True)
    # Spec 2026-09-two-factor-authentication.md §5.4 (door 4): the IdP owns
    # authentication, so a login via this provider is never challenged for a
    # local TOTP factor. Opting in here instead refuses the login outright
    # unless the provider's userinfo response names an MFA method in its
    # ``amr`` claim (RFC 8176) — see accounts.mfa.OAUTH_MFA_AMR_VALUES.
    # Default False: most providers never asked to send amr, so requiring it
    # would break login for reasons the admin didn't opt into.
    require_mfa_claim = models.BooleanField(
        default=False,
        help_text="Refuse login unless the provider's userinfo response names an MFA method in its amr claim.",
    )
    trust_missing_email_verified = models.BooleanField(
        default=False,
        help_text="Only for trusted providers that verify email ownership but omit email_verified.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def client_secret(self):
        return stored_credentials.decrypt(self, self.client_secret_encrypted) if self.client_secret_encrypted else ""

    @client_secret.setter
    def client_secret(self, value):
        self.client_secret_encrypted = stored_credentials.encrypt(self, value) if value else ""

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.display_name


class SocialAccount(models.Model):
    """Persists the link between a Django user and an OAuth provider identity."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="social_accounts")
    provider = models.ForeignKey(OAuthProvider, on_delete=models.CASCADE, related_name="social_accounts")
    from_participant_link = models.BooleanField(default=False, editable=False)
    uid = models.CharField(max_length=500, help_text="Unique identifier returned by the provider (sub / id).")
    extra_data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("provider", "uid")
        ordering = ["provider__name", "id"]

    def __str__(self):
        return f"{self.user} @ {self.provider}"


class OAuthState(models.Model):
    """Short-lived CSRF state token for an in-flight OAuth authorisation request."""

    TTL = timedelta(minutes=10)

    state_hash = models.CharField(max_length=64, unique=True, db_index=True, editable=False)
    state = _issued_value("state_hash")
    # Versioned browser and provider binding. Never store the PKCE verifier.
    binding = models.CharField(max_length=64, default="", editable=False)
    provider = models.ForeignKey(OAuthProvider, on_delete=models.CASCADE)
    # If set, this is a *link* request; the completed callback attaches the
    # social account to this user instead of creating a new session.
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    session_version = models.PositiveIntegerField(null=True, editable=False)
    login_id = models.UUIDField(null=True, editable=False)
    from_participant_link = models.BooleanField(default=False, editable=False)
    linked_with_mfa = models.BooleanField(default=False, db_default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def is_valid(self) -> bool:
        return timezone.now() < self.created_at + self.TTL


class OAuthExchangeCode(models.Model):
    """Very short-lived one-time code the frontend exchanges for JWT tokens."""

    TTL = timedelta(seconds=60)

    code_hash = models.CharField(max_length=64, unique=True, db_index=True, editable=False)
    code = _issued_value("code_hash")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    def is_valid(self) -> bool:
        return timezone.now() < self.created_at + self.TTL


class VatRate(models.Model):
    rate = models.DecimalField(
        max_digits=5,
        decimal_places=4,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        help_text="VAT rate as decimal fraction (e.g. 0.0810 for 8.10%).",
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-valid_from", "-created_at", "id"]

    def clean(self):
        if self.valid_to and self.valid_to < self.valid_from:
            raise ValidationError({"valid_to": "valid_to must be on or after valid_from."})

        overlap_exists = active_during(
            VatRate.objects.exclude(pk=self.pk), self.valid_from, self.valid_to or date.max
        ).exists()
        if overlap_exists:
            raise ValidationError(
                "VAT rate ranges must not overlap. Adjust valid_from/valid_to so only one rate is active per day."
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @classmethod
    def active_for_day(cls, day: date):
        return active_on(cls.objects, day).order_by("-valid_from", "-created_at").first()

    def __str__(self):
        valid_to = self.valid_to.isoformat() if self.valid_to else "open"
        return f"VAT {self.rate} ({self.valid_from} - {valid_to})"


FeatureFlag.register(
    FeatureFlag.ZEV_SELF_REGISTRATION_ENABLED,
    default=True,
    description="Allow ZEV owner self-registration from the login page.",
)
FeatureFlag.register(
    FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED,
    default=False,
    description="Show the feasibility calculator in navigation and allow its API to be used.",
)
FeatureFlag.register(
    FeatureFlag.PARTICIPANT_GEOCODING_ENABLED,
    default=False,
    description=(
        "Send building addresses to the public OpenStreetMap Nominatim API to look up "
        "building footprints for the participants map (ADR 0012). Off by default because it "
        "transfers address data to a third-party service."
    ),
)
FeatureFlag.register(
    FeatureFlag.MCP_SERVER_ENABLED,
    default=False,
    description=(
        "Allow AI assistants to read openZEV data through the MCP endpoint (/api/v1/mcp/) "
        "using a user's API key. Answers are sent to the assistant's LLM provider, "
        "which may be a third party outside Switzerland."
    ),
)
FeatureFlag.register(
    FeatureFlag.PRICE_FEED_ENABLED,
    default=False,
    description=(
        "Allow members of every enabled community to issue tokens for its electricity prices. "
        "Tokens cannot access meter readings."
    ),
)
FeatureFlag.register(
    FeatureFlag.ANALYTICS_TOKENS_ENABLED,
    default=False,
    description=(
        "Read-only analytics tokens let external tools receive meter data. Admins, managers and "
        "viewers can share a whole community’s data. Participants can share their own."
    ),
)


def _integration_key_configured() -> bool:
    from metering.supplementary.crypto import encryption_configured

    return encryption_configured()


FeatureFlag.register(
    FeatureFlag.SUPPLEMENTARY_ENERGY_DATA_ENABLED,
    default=False,
    description=(
        "Let participants with PV behind their meter connect their own energy data (Solar Manager, "
        "push or file) for statistics only, never billing (ADR 0030). On by default once "
        "INTEGRATION_ENCRYPTION_KEYS is set. Solar Manager calls the vendor's cloud."
    ),
    dynamic_default=_integration_key_configured,
)
FeatureFlag.register(
    FeatureFlag.LIVE_ENERGY_DATA_ENABLED,
    default=False,
    description=(
        "Live power from energy data sources (push), ZEV-operated meters and the grid connection "
        "point. Needs the energy data feature too. Values are indicative, short-lived, never billing (ADR 0044)."
    ),
)
