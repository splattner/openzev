"""One operation per proof. Issuance and use both run under the account lock (ADR 0065)."""

import json
import secrets
from datetime import timedelta
from typing import Literal, NamedTuple

from django.contrib.auth.hashers import check_password
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import AccessToken

from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event
from config.api_errors import ApiErrorSerializer
from config.cache import delete_if_value

from . import emails, mfa, mfa_crypto, passkeys
from .api_keys import hash_secret, verify_secret
from .jwt_utils import (
    INITIAL_SETUP_CLAIM, PASSWORD_RECOVERY_CLAIM, impersonator_of, is_participant_link_session, password_recovery_deadline,
)
from .models import TotpDevice
from .serializers import PasswordField
from .session_revocation import lock_current_session
from .throttling import AccountRateThrottle

WINDOW = timedelta(minutes=5)
SALT = "accounts.reauthenticate"
EXPIRED = {"code": "reauth_expired", "detail": "Verification expired. Start the action again."}
UNAVAILABLE = {"code": "reauth_unavailable", "detail": "Set up a password or passkey first."}


class Approval(NamedTuple):
    session: str
    deadline: float


def binding(user, token, *, purpose=None):
    """Invalidate unfinished operations on session or credential changes.

    Don't include counters or used_at. Checking a factor advances those.
    Include recovery set membership so reissuing codes retires old proofs.
    """
    if (not isinstance(token, AccessToken) or not token.get("jti") or impersonator_of(token)
            or not user.is_active
            or str(token.get("user_id")) != str(user.pk) or token.get("sv", 0) != user.session_version):
        raise PermissionDenied(UNAVAILABLE)
    if token.get("exp", 0) <= timezone.now().timestamp():
        raise PermissionDenied(EXPIRED)
    if user.must_change_password:
        # Pending accounts may verify only the exact password operation
        # needed to finish setup, never general credential management.
        if purpose != "set_password" and not (purpose == "change_password" and user.has_usable_password()):
            raise PermissionDenied(UNAVAILABLE)
    return _credential_digest(user, token["jti"])


def _credential_digest(user, jti):
    state = [
        user.pk, user.session_version, jti, user.password, user.email, user.password_from_participant_link,
        user.must_change_password,
        list(TotpDevice.objects.filter(user=user, confirmed_at__isnull=False).values_list("pk", flat=True)),
        list(user.webauthn_credentials.order_by("pk").values_list("pk", flat=True)),
        list(user.mfa_recovery_codes.order_by("pk").values_list("pk", flat=True)),
        list(user.social_accounts.order_by("pk").values_list(
            "pk", "provider__updated_at", "provider__enabled", "provider__trust_missing_email_verified",
            "from_participant_link",
        )),
    ]
    return salted_hmac(SALT, json.dumps(state, default=str), algorithm="sha256").hexdigest()


def provider_proves_email(profile, email, *, trust_missing=False):
    if not isinstance(profile, dict) or not isinstance(profile.get("email"), str):
        return False
    return (
        bool(email) and profile["email"].strip().casefold() == email.casefold()
        and (profile.get("email_verified") is True or (trust_missing and "email_verified" not in profile))
    )


def _mail_setup_allowed(user, token):
    """Only bootstrap a local credential for a federated account via its established mailbox."""
    if not user.email or is_participant_link_session(token):
        return False
    identities = user.social_accounts.filter(provider__enabled=True, from_participant_link=False).select_related("provider")
    return any(
        provider_proves_email(identity.extra_data, user.email, trust_missing=identity.provider.trust_missing_email_verified)
        for identity in identities
    )


def has_other_login(user, *, passkey=None, identity=None):
    return (
        user.has_usable_password()
        or user.webauthn_credentials.exclude(pk=passkey).exists()
        or user.social_accounts.exclude(pk=identity).filter(provider__enabled=True, from_participant_link=False).exists()
    )


def _passkeys(user, token):
    # A credential descended from a participant link must never establish
    # an independent credential through an unrelated browser session.
    keys = user.webauthn_credentials.all()
    return keys if is_participant_link_session(token) else keys.filter(from_participant_link=False)


def _methods(user, token, setup):
    methods = []
    if _passkeys(user, token).exists():
        methods.append("passkey")
    if (user.has_usable_password() and not user.temporary_password_expired
            and (is_participant_link_session(token) or not user.password_from_participant_link)):
        methods.append("password")
    elif setup and not user.has_usable_password() and not user.webauthn_credentials.exists() and _mail_setup_allowed(user, token):
        methods.append("email")
    if not methods:
        now = timezone.now().timestamp()
        if setup and 0 < token.get(PASSWORD_RECOVERY_CLAIM, 0) <= now:
            raise PermissionDenied({"code": "reauth_link_expired", "detail": "Sign in again with a participant link."})
        if setup and 0 < token.get(INITIAL_SETUP_CLAIM, 0) <= now:
            raise PermissionDenied({"code": "reauth_setup_expired", "detail": "Use Forgot password on the sign-in page."})
        raise PermissionDenied(UNAVAILABLE)
    if mfa.has_any_factor(user):
        methods.extend(mfa.challenge_methods(user))
    return methods


def _key(namespace, token):
    return f"reauth:{namespace}:{hash_secret(token)}"


def require(request, user, *, purpose: Literal["set_password", "change_password", "register_passkey"] | None = None):
    """Consume one opaque token at the intended method and resource, or issue a challenge."""
    session = binding(user, request.auth, purpose=purpose)
    action = f"{request.method} {request.path}"
    proof = request.headers.get("X-Reauth-Token")
    if proof:
        key = _key("proof", proof)
        value = cache.get(key)
        if value:
            expected_session, expected_action, deadline = json.loads(value)
            if (session == expected_session and action == expected_action
                    and timezone.now().timestamp() < deadline and delete_if_value(key, value)):
                return Approval(session, deadline)
        raise PermissionDenied(EXPIRED)

    # A participant link that just authenticated a credentialless participant
    # may establish their first password or passkey. Never an API key or IdP.
    if (purpose == "register_passkey" and not user.has_usable_password() and not user.social_accounts.exists()
            and not mfa.has_any_factor(user) and (until := password_recovery_deadline(request.auth, user))):
        return Approval(session, min(until, timezone.now() + WINDOW).timestamp())

    methods = _methods(user, request.auth, purpose in {"set_password", "register_passkey"})
    challenge = signing.dumps({
        "session": session, "action": action, "methods": methods, "nonce": secrets.token_hex(16),
        "purpose": purpose,
    }, salt=SALT)
    raise PermissionDenied({
        "code": "reauth_required", "detail": "Confirm your identity to continue.",
        "params": {"challenge": challenge, "methods": methods, "user_id": str(user.pk)},
    })


def require_admin(request):
    # Some callers outside the accounts app also accept API keys for
    # ordinary writes. Only a browser JWT can authorize a new login.
    if not isinstance(request.auth, AccessToken):
        raise PermissionDenied(UNAVAILABLE)
    actor = lock_current_session(request)
    if not actor.is_admin:
        raise PermissionDenied()
    require(request, actor)


def remember(key, approval: Approval):
    """Carry only the remainder of the proof lifetime across a multi-step operation."""
    remaining = approval.deadline - timezone.now().timestamp()
    if remaining <= 0:
        raise PermissionDenied(EXPIRED)
    cache.set(_key("continue", key), tuple(approval), timeout=remaining)


def pending(key):
    saved = cache.get(_key("continue", key))
    return saved if saved and timezone.now().timestamp() < saved[1] else None


def current(key, session):
    saved = pending(key)
    return saved is not None and saved[0] == session


def _verify_passkey(request, user, challenge, credential):
    try:
        stored, verified = passkeys.complete_authentication(credential, scope=challenge)
    except passkeys.PasskeyCeremonyError:
        return False
    if stored.user_id != user.pk:
        return False
    locked = _passkeys(user, request.auth).select_for_update().filter(pk=stored.pk).first()
    if locked is None:
        return False
    if passkeys.is_sign_count_regression(locked.sign_count, verified.new_sign_count):
        record_audit_event(
            request=request, action_category=AuditActionCategory.AUTH, action_type="auth.passkey.sign_count_regression",
            target_type="accounts.User", target=user, target_id=str(user.pk), user=user,
            summary="Passkey signature counter failed to advance during identity verification.",
            status=AuditEventStatus.DENIED,
            metadata={"passkey": str(locked.pk), "stored": locked.sign_count, "reported": verified.new_sign_count},
        )
        return False
    locked.sign_count = verified.new_sign_count
    locked.last_used_at = timezone.now()
    locked.save(update_fields=["sign_count", "last_used_at"])
    return True


class ReauthThrottle(AccountRateThrottle):
    scope = "auth_reauth"


class ConfirmationThrottle(ReauthThrottle):
    def get_cache_key(self, request, view):
        key = super().get_cache_key(request, view)
        # Starting WebAuthn never checks a credential. Limit starts separately
        # so an assertion and a password attempt each cost one verification.
        if isinstance(request.data, dict) and request.data.get("method") == "begin_passkey":
            return f"{key}:begin"
        return key


class ReauthInput(serializers.Serializer):
    challenge = serializers.CharField(max_length=4096)
    method = serializers.ChoiceField(choices=["password", "passkey", "begin_passkey", "send_email", "email"])
    password = PasswordField(required=False)
    code = serializers.CharField(write_only=True, required=False, max_length=256)
    email_code = serializers.CharField(write_only=True, required=False, max_length=64)
    credential = serializers.DictField(required=False)


class ReauthenticateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ConfirmationThrottle]

    @extend_schema(request=ReauthInput, responses={
        200: dict, 202: dict, 400: ApiErrorSerializer, 403: ApiErrorSerializer, 429: ApiErrorSerializer, 503: ApiErrorSerializer,
    })
    def post(self, request):
        serializer = ReauthInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            user = lock_current_session(request)
            # A concurrent operation may have held the row past either expiry.
            try:
                challenge = signing.loads(data["challenge"], salt=SALT, max_age=WINDOW)
            except signing.BadSignature:
                raise PermissionDenied(EXPIRED) from None
            session = binding(user, request.auth, purpose=challenge["purpose"])
            if challenge["session"] != session:
                raise PermissionDenied(EXPIRED)
            if data["method"] != "send_email" or "email" not in challenge["methods"]:
                return self._verify(request, user, session, challenge, data)
            # Serialize replacements with verification, but release the lock before SMTP.
            code = secrets.token_hex(8)
            key = _key("mail", challenge["nonce"])
            digest = hash_secret(code)
            cache.set(key, digest, timeout=WINDOW.seconds)

        subject, body = emails.setup_code(request, code)
        if not send_mail(subject, body, None, [user.email], fail_silently=True):
            delete_if_value(key, digest)
            return Response({"code": "reauth_mail_failed", "detail": "Could not send a code."}, status=503)
        return Response({"detail": "Code sent."}, status=202)

    def _verify(self, request, user, session, challenge, data):
        nonce = challenge["nonce"]
        method = data["method"]
        methods = challenge["methods"]
        if method == "begin_passkey" and "passkey" in methods:
            return Response(passkeys.begin_authentication(scope=nonce, credentials=_passkeys(user, request.auth)))
        reason = None
        if method == "passkey" and method in methods:
            ok = _verify_passkey(request, user, nonce, data.get("credential", {}))
        else:
            ok = False
            factor = None
            if method == "password" and method in methods:
                ok = "password" in data and check_password(data["password"], user.password) and not user.temporary_password_expired
            elif method == "email" and method in methods:
                key = _key("mail", nonce)
                digest = cache.get(key)
                ok = digest is not None and verify_secret(data.get("email_code", ""), digest)
            if ok and mfa.has_any_factor(user):
                ok, factor, reason = mfa.verify_mfa_code(user, data.get("code", ""))
            if ok and method == "email":
                ok = delete_if_value(key, digest)
            if ok and factor:
                method = f"{method}+{factor}"

        metadata = {"method": method}
        if not ok:
            metadata["reason"] = reason or "invalid_credentials"
        record_audit_event(
            request=request, action_category=AuditActionCategory.AUTH, action_type="auth.reauthenticate",
            target_type="accounts.User", target=user, target_id=str(user.pk), user=user,
            summary="Confirmed identity." if ok else "Identity confirmation failed.",
            status=AuditEventStatus.SUCCESS if ok else AuditEventStatus.FAILED, metadata=metadata,
        )
        if reason in mfa_crypto.KEY_FAILURE_REASONS:
            return Response({"code": "totp_unavailable", "detail": "Cannot check this code."}, status=503)
        if not ok:
            return Response({"code": "reauth_failed", "detail": "Could not verify your credentials."}, status=400)

        proof = secrets.token_urlsafe(32)
        deadline = (timezone.now() + WINDOW).timestamp()
        cache.set(_key("proof", proof), json.dumps([session, challenge["action"], deadline]), timeout=WINDOW.seconds)
        return Response({"proof": proof}, headers={"Cache-Control": "no-store"})
