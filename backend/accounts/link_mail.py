"""One-shot signup and recovery requests. Only an opaque ID crosses the broker."""

from base64 import urlsafe_b64encode
from dataclasses import asdict, dataclass
import hashlib
import json
import logging
from math import ceil
import secrets
from time import time
from uuid import uuid4

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.db import IntegrityError, transaction
from django.db.models import Q, Value
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac
from django.utils.text import slugify
from redis.exceptions import RedisError

from audit.models import AuditActionCategory
from audit.services import record_audit_event
from config.cache import delete_if_value, get_primary, touch_if_value
from config.log_context import LogContext, current_context
from config.logging import Event
from config.safe_format import render_with_fallback
from invoices.email_context import build_verification_email_context

from . import emails, password_reset
from .models import EmailVerificationToken, FeatureFlag, User, UserRole
from .tasks import deliver_account_link

logger = logging.getLogger(__name__)
SIGNUP = "register"
RESET = "password-reset"
COOLDOWN = 15 * 60
MAX_AGE = 5 * 60
_STATE_FIELDS = ("pk", "email", "password", "session_version", "is_active", "independent_login_required")


def _cipher():
    # Short-lived requests may expire on SECRET_KEY rotation, just like signed links.
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"accounts.link-mail.v1")
    return Fernet(urlsafe_b64encode(key.derive(settings.SECRET_KEY.encode())))


def _fingerprint(state):
    # Same digest and payload size also for a missing account. Never cache the password hash.
    return salted_hmac("accounts.link-mail.state", json.dumps(state), algorithm="sha256").hexdigest()


@dataclass(frozen=True, repr=False)
class LinkRequest:
    job_id: str
    purpose: str
    email: str
    language: str
    state: str
    deadline: float
    audit_request_id: str | None = None
    audit_ip_address: str | None = None
    audit_user_agent: str = ""

    @property
    def slot(self):
        return _slot(self.purpose, self.email)

    def require_current(self):
        owner = get_primary(self.slot)
        if time() >= self.deadline:
            raise _Expired
        if owner != self.job_id:
            if owner is None:
                logger.warning(Event.LINK_RESERVATION_MISSING)
            raise _Superseded


def _slot(purpose, email):
    return f"{purpose}-mail:" + hashlib.sha256(email.lower().encode()).hexdigest()


def _release_mail_slot(key, job_id):
    try:
        delete_if_value(key, job_id)
    except (RedisError, OSError) as exc:
        logger.error(Event.LINK_RESERVATION_FAILED, extra={"exception_class": type(exc)})


def _account(email):
    # Use the same expression and predicate as accounts_user_email_unique_ci.
    return User.objects.exclude(email="").alias(address=Lower("email")).filter(address=Lower(Value(email)))


def _job_key(job_id):
    return f"account-link:v1:{job_id}"


def enqueue(request, email, *, purpose):
    """Publish even on cooldown so response time cannot reveal a failed delivery."""
    job_id = str(uuid4())
    deadline = time() + MAX_AGE
    slot = _slot(purpose, email)
    cache.add(slot, job_id, MAX_AGE)
    try:
        state = _account(email).values_list(*_STATE_FIELDS).first()
        job = LinkRequest(
            job_id=job_id, purpose=purpose, email=email, language=emails.request_language(request),
            state=_fingerprint(state), deadline=deadline,
            audit_request_id=getattr(request, "audit_request_id", None) if purpose == RESET else None,
            audit_ip_address=getattr(request, "audit_ip_address", None) if purpose == RESET else None,
            audit_user_agent=getattr(request, "audit_user_agent", "")[:500] if purpose == RESET else "",
        )
        sealed = _cipher().encrypt(json.dumps(asdict(job)).encode()).decode()
    except Exception as exc:
        logger.error(Event.LINK_QUEUE_FAILED, extra={"error_code": "link_prepare", "exception_class": type(exc)})
        _release_mail_slot(slot, job_id)
        return

    key = _job_key(job_id)
    try:
        cache.set(key, sealed, MAX_AGE)
    except (RedisError, OSError):
        _release_mail_slot(slot, job_id)
        raise
    # Keep the safe request ID and exclude any signed-in user from broker headers.
    context = current_context.set(LogContext(request_id=current_context.get().request_id))
    try:
        deliver_account_link.apply_async(args=(job_id,), expires=MAX_AGE, retry=False)
    except Exception as exc:
        logger.error(Event.LINK_QUEUE_FAILED, extra={"error_code": "link_publish", "exception_class": type(exc)})
        # Publication may actually have succeeded. Race the worker for the
        # same atomic claim before freeing its reservation.
        try:
            if delete_if_value(key, sealed):
                _release_mail_slot(slot, job_id)
        except (RedisError, OSError) as error:
            logger.error(Event.LINK_RESERVATION_FAILED, extra={"exception_class": type(error)})
    finally:
        current_context.reset(context)


class _Superseded(Exception):
    """Another request owns the slot, or the slot is gone."""


class _Expired(Exception):
    """The deadline passed before handoff to SMTP."""


class RecordingError(Exception):
    """SMTP accepted the message but bookkeeping failed."""

    def __init__(self, exception_class):
        self.exception_class = exception_class


def deliver(job_id):
    key = _job_key(job_id)
    sealed = get_primary(key)
    if not sealed:
        logger.warning(Event.LINK_REQUEST_MISSING)
        return
    if not delete_if_value(key, sealed):
        return
    # Check the authenticated deadline below. A second TTL would make expiry
    # indistinguishable from a key mismatch or damaged ciphertext.
    job = LinkRequest(**json.loads(_cipher().decrypt(sealed)))
    if job.job_id != job_id:
        logger.warning(Event.LINK_REQUEST_MISSING)
        return

    try:
        remaining = ceil(job.deadline - time())
        if remaining <= 0:
            raise _Expired
        # Preserve the original 15 minutes from submission, including time in
        # the queue. Only the winner extends its slot, before eligibility checks.
        timeout = COOLDOWN - MAX_AGE + min(MAX_AGE, remaining)
        if not touch_if_value(job.slot, job_id, timeout):
            return

        prepared = _prepare(job)
        if prepared is None:
            return
        user, token, previous_ids = prepared
        if job.purpose == SIGNUP:
            message = _verification_message(user, token, language=job.language)
        else:
            url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password#token={token}"
            message = emails.password_reset_message(user.email, url, language=job.language)
        # Even a template read can block. Check just before handing off to SMTP.
        job.require_current()
        if message.send(fail_silently=False) != 1:
            raise RuntimeError("No message delivered")
    except _Superseded:
        return
    except _Expired:
        logger.warning(Event.LINK_REQUEST_EXPIRED)
        _release_mail_slot(job.slot, job.job_id)
        return
    except Exception:
        _release_mail_slot(job.slot, job.job_id)
        raise

    # Nothing after the handoff may reopen the slot or resend the message.
    try:
        if job.purpose == SIGNUP:
            _retire_previous_signup_links(user, token, previous_ids)
        else:
            record_audit_event(
                request=job, action_category=AuditActionCategory.AUTH, action_type="password.reset_requested",
                target_type="accounts.User", target=user, target_id=str(user.pk), target_display=user.email,
                summary="Password reset link sent.",
            )
    except Exception as exc:
        raise RecordingError(type(exc)) from None


@transaction.atomic
def _prepare(job):
    """Revalidate after the lock wait and issue at worker time, never at enqueue time."""
    user = _account(job.email).select_for_update().first()
    state = tuple(getattr(user, field) for field in _STATE_FIELDS) if user else None
    job.require_current()
    if _fingerprint(state) != job.state:
        return None

    if job.purpose == RESET:
        if not password_reset.can_reset(user):
            return None
        job.require_current()
        return user, password_reset.issue_token(user), ()

    if job.purpose != SIGNUP or not FeatureFlag.is_enabled(FeatureFlag.ZEV_SELF_REGISTRATION_ENABLED):
        return None
    if user is None:
        user = _create_pending_user(job.email)
        if user is None:
            return None
    elif not _is_pending_self_registration(user):
        return None
    previous_ids = list(user.email_verification_tokens.filter(
        purpose=EmailVerificationToken.Purpose.SIGNUP, consumed_at__isnull=True,
    ).values_list("pk", flat=True))
    token = EmailVerificationToken.objects.create(user=user, token=secrets.token_urlsafe(48))
    # Roll back both writes if either insert outlasted the reservation.
    job.require_current()
    return user, token, previous_ids


def _verification_message(user, token, *, language) -> EmailMessage:
    from invoices.models import EMAIL_TEMPLATE_DEFAULTS, REQUEST_EMAIL_DEFAULTS_IT, EmailTemplate

    templates = REQUEST_EMAIL_DEFAULTS_IT if language == "it" else EMAIL_TEMPLATE_DEFAULTS
    defaults = templates["email_verification"]
    override = EmailTemplate.objects.filter(template_key="email_verification").first()
    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email#token={token.token}"
    context = build_verification_email_context(verify_url=verify_url)

    def render(field):
        return render_with_fallback(
            getattr(override, field) if override else defaults[field],
            defaults[field],
            context,
            on_error=lambda exc: logger.warning(Event.LINK_TEMPLATE_FALLBACK, extra={"exception_class": type(exc)}),
        )

    return EmailMessage(
        subject=render("subject"),
        body=render("body"),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )


def _is_pending_self_registration(user) -> bool:
    """Pending signup: inactive, no password, signup history only. Call under the user lock."""
    tokens = user.email_verification_tokens
    Purpose = EmailVerificationToken.Purpose
    return (
        not user.is_active
        and not user.has_usable_password()
        and tokens.filter(purpose=Purpose.SIGNUP).exists()
        and not tokens.filter(Q(purpose=Purpose.INVITATION) | Q(consumed_at__isnull=False)).exists()
    )


def _create_pending_user(email: str):
    """Retry username collisions, but never issue for an address taken in the meantime."""
    local = slugify(email.split("@", 1)[0]).replace("-", ".") if "@" in email else ""
    suffix_bytes = 8
    limit = User._meta.get_field("username").max_length
    base = (local or "owner")[:limit - 2 * suffix_bytes]
    candidates = [base, *(f"{base}{n}" for n in range(2, 11))]
    for _ in range(3):
        occupied = set(User.objects.filter(username__in=candidates).values_list("username", flat=True))
        username = next((name for name in candidates if name not in occupied), None)
        if username is None:
            username = f"{base}{secrets.token_hex(suffix_bytes)}"
        try:
            with transaction.atomic():
                return User.objects.create_user(
                    username=username,
                    email=email,
                    role=UserRole.USER,
                    may_create_zev=True,
                    is_active=False,
                    must_change_password=True,
                )
        except IntegrityError:
            if _account(email).exists():
                return None
            if not User.objects.filter(username=username).exists():
                raise
    raise IntegrityError("Could not find a free username for a new registration")


def _retire_previous_signup_links(user, token, previous_ids) -> None:
    """Retire earlier links after delivery; preserve later issuances and completed transitions."""
    if not previous_ids:
        return
    with transaction.atomic():
        locked = User.objects.select_for_update().filter(pk=user.pk).first()
        if locked is None or locked.is_active:
            return
        if locked.email_verification_tokens.filter(pk=token.pk, consumed_at__isnull=True).exists():
            locked.email_verification_tokens.filter(pk__in=previous_ids, consumed_at__isnull=True).delete()
