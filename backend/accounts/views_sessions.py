"""Browser session activity, renewed authentication and self-service revocation."""

import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import AuditEventStatus
from config.api_errors import ApiErrorSerializer
from config.cache import delete_if_value

from . import passkeys
from .api_keys import hash_secret
from .cookies import ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE, clear_auth_cookies
from .jwt_utils import is_participant_link_session
from .models import BrowserSession
from .session_revocation import keep_current_session, lock_current_session, revoke_sessions, valid_parent
from .throttling import AccountRateThrottle
from .views_passkeys import record_passkey_use
from .views_security import _audit


class SessionActivityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return _remaining(request.auth.browser_session)

    @transaction.atomic
    def post(self, request):
        # Refresh, background queries and polling never advance this clock.
        lock_current_session(request)
        session = request.browser_session
        now = timezone.now()
        if session.deadline <= now:
            raise AuthenticationFailed()
        if now > session.last_active_at:
            session.last_active_at = now
            session.save(update_fields=["last_active_at"])
        return _remaining(session)


def _remaining(session):
    return Response({"remaining_seconds": max(0, int((session.deadline - timezone.now()).total_seconds()))})


class SessionThrottle(AccountRateThrottle):
    scope = "session_inspect"


class SessionRevokeThrottle(AccountRateThrottle):
    scope = "session_revoke"

    def get_cache_key(self, request, view):
        # Invalid approvals on one login cannot use another device's budget.
        handle = request.auth.browser_session.handle
        return self.cache_format % {"scope": self.scope, "ident": hash_secret(str(handle))}


class InspectionInput(serializers.Serializer):
    password = serializers.CharField(required=False, write_only=True, trim_whitespace=False, max_length=4096)
    begin_passkey = serializers.BooleanField(required=False)
    credential = serializers.DictField(required=False, write_only=True)


class RevokeInput(serializers.Serializer):
    proof = serializers.CharField(write_only=True, max_length=128)


def _binding(request, user):
    if user.must_change_password or request.browser_session.parent_id:
        raise PermissionDenied()
    # Never accept a proof from another login, a previous access token, or a
    # credential that has been changed or removed since inspection.
    keys = list(user.webauthn_credentials.order_by("pk").values_list("pk", "from_participant_link"))
    state = (user.pk, user.session_version, request.browser_session.pk, request.auth["jti"],
             request.browser_session.refresh_digest, user.password, user.password_from_participant_link, keys)
    return salted_hmac("accounts.inspect_sessions", repr(state), algorithm="sha256").hexdigest()


def _proof_key(proof):
    return "session-inspection:" + hash_secret(proof)


def _verify_passkey(request, credential, scope, keys):
    try:
        stored, verified = passkeys.complete_authentication(credential, scope=scope)
    except passkeys.PasskeyCeremonyError:
        return False
    key = keys.select_for_update().filter(pk=stored.pk).first()
    return key is not None and record_passkey_use(request, key, verified.new_sign_count)


class InspectSessionsView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [SessionThrottle]

    @extend_schema(request=InspectionInput, responses={200: dict, 403: ApiErrorSerializer, 429: ApiErrorSerializer})
    @transaction.atomic
    def post(self, request):
        user = lock_current_session(request)
        binding = _binding(request, user)
        serializer = InspectionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        participant = is_participant_link_session(request.auth)
        keys = user.webauthn_credentials.all()
        if not participant:
            keys = keys.filter(from_participant_link=False)
        scope = f"sessions:{binding}"
        if data.get("begin_passkey"):
            return Response(passkeys.begin_authentication(scope=scope, credentials=keys))
        if "credential" in data:
            verified = _verify_passkey(request, data["credential"], scope, keys)
        else:
            verified = (bool(data.get("password")) and (participant or not user.password_from_participant_link)
                        and check_password(data["password"], user.password))
        if not verified:
            _audit(request, "auth.sessions.inspect_denied", user, "Session verification failed.",
                   actor=user, status_=AuditEventStatus.DENIED)
            return Response({"code": "session_verification_failed", "detail": "Verification failed."}, status=403)

        now = timezone.now()
        current = request.browser_session
        if current.deadline <= now or request.auth["exp"] <= now.timestamp():
            raise AuthenticationFailed()
        sessions = BrowserSession.objects.filter(
            user=user, version=user.session_version, expires_at__gt=now,
            last_active_at__gt=now - settings.BROWSER_SESSION_IDLE,
        ).select_related("parent__user").order_by("-last_active_at")
        proof = secrets.token_urlsafe(32)
        cache.set(_proof_key(proof), binding, timeout=int(timedelta(minutes=5).total_seconds()))
        return Response({
            "proof": proof,
            "sessions": [
                {
                    "id": str(row.handle), "current": row.pk == current.pk, "device": row.device,
                    "impersonation": bool(row.parent_id), "started_at": row.started_at,
                    "last_active_at": row.last_active_at, "expires_at": row.deadline,
                }
                for row in sessions if valid_parent(row, now)
            ],
        })


class RevokeOwnSessionsView(APIView):
    """Consume one inspection grant for the selected login or every other device."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [SessionRevokeThrottle]

    @extend_schema(request=RevokeInput, responses={200: dict, 403: ApiErrorSerializer, 404: ApiErrorSerializer})
    @transaction.atomic
    def post(self, request, handle=None):
        user = lock_current_session(request)
        binding = _binding(request, user)
        serializer = RevokeInput(data=request.data)
        if not serializer.is_valid() or not delete_if_value(_proof_key(serializer.validated_data["proof"]), binding):
            return Response({"code": "session_proof_expired", "detail": "Verify your identity again."}, status=403)
        if handle is None:
            scope = "others"
            revoke_sessions(user)
            response = Response({"detail": "All other sessions were signed out."})
            keep_current_session(request, response, user)
        else:
            row = BrowserSession.objects.select_for_update().filter(user=user, handle=handle).first()
            if not row or row.deadline <= timezone.now():
                return Response({"code": "session_not_found", "detail": "Session no longer active."}, status=404)
            scope = "current" if row.pk == request.browser_session.pk else "single"
            row.delete()
            response = Response({"detail": "Session signed out."})
            if scope == "current":
                clear_auth_cookies(response)
                clear_auth_cookies(response, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE)
        _audit(request, "auth.sessions.revoked", user, "Signed out selected sessions.",
               actor=user, metadata={"scope": scope})
        return response
