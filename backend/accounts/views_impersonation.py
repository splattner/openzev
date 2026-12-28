"""Admin impersonation for active non-admin accounts.

Issue target-user tokens, preserve the original session, and audit start and end.
"""

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError

from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event

from .authentication import ApiKeyAuthentication, CookieJWTAuthentication
from .cookies import (
    ACCESS_COOKIE,
    ADMIN_ACCESS_COOKIE,
    ADMIN_REFRESH_COOKIE,
    REFRESH_COOKIE,
    clear_auth_cookies,
    read_cookie,
    set_auth_cookies,
)
from .jwt_utils import MFA_VERIFIED_CLAIM, impersonator_of, make_jwt_for_user
from . import privileged_mfa
from .models import User
from .permissions import IsAdmin
from .serializers import SessionRejectionSerializer, UserSerializer
from .session_revocation import live_session, locked_users, rotate_refresh

# Impersonation covers the account's full access.
# Admin and inactive accounts are excluded.

ACTION_TYPE = "impersonation.issue_token"
EXPIRED_IMPERSONATION = {
    "detail": "Impersonation ended. Sign in again.",
    "code": "impersonation_session_expired",
}


def _record(request, *, summary, event_status=AuditEventStatus.SUCCESS, target=None,
            target_id="", target_display="", metadata=None):
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.AUTH,
        action_type=ACTION_TYPE,
        target_type="accounts.User",
        target=target,
        target_id=target_id,
        target_display=target_display,
        summary=summary,
        status=event_status,
        metadata=metadata,
    )


class ImpersonateParticipantView(APIView):
    """Issue tokens as ``user_id`` while parking the caller's own tokens."""

    permission_classes = [IsAuthenticated, IsAdmin]

    def permission_denied(self, request, message=None, code=None):
        # Matches the event the hand-written admin check used to write. Only an
        # authenticated non-admin is recorded; an anonymous caller gets a 401
        # and is not a governance event.
        if request.user.is_authenticated:
            user_id = self.kwargs.get("user_id")
            _record(
                request,
                summary="Denied impersonation token issuance by non-admin.",
                event_status=AuditEventStatus.DENIED,
                target_id=str(user_id),
                target_display=str(user_id),
            )
        super().permission_denied(request, message=message, code=code)

    @extend_schema(request=None, responses={200: dict, 403: SessionRejectionSerializer})
    @transaction.atomic
    def post(self, request, user_id: int, *args, **kwargs):
        accounts = locked_users(request.auth, user_id)
        admin = accounts.get(str(request.user.pk))
        parent = live_session(request.auth, admin, lock=True)
        if not parent or parent.parent_id or not admin.is_admin or admin.must_change_password:
            raise AuthenticationFailed("This session cannot impersonate another account.")
        privileged_mfa.enforce(request, admin, request.auth)
        target_user = accounts.get(str(user_id))
        if target_user is None:
            _record(
                request,
                summary=f"Impersonation target user {user_id} not found.",
                event_status=AuditEventStatus.FAILED,
                target_id=str(user_id),
                target_display=str(user_id),
            )
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        display = target_user.email or target_user.username

        if target_user.must_change_password:
            _record(
                request, summary="Denied impersonation during password setup.",
                event_status=AuditEventStatus.DENIED, target=target_user, target_id=str(target_user.pk),
                target_display=display,
            )
            return Response(
                {"code": "initial_password_required", "detail": "The account must finish password setup first."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if target_user.is_admin or not target_user.is_active:
            _record(
                request,
                summary=f"Denied impersonation for {display}: admin or inactive account.",
                event_status=AuditEventStatus.DENIED,
                target=target_user,
                target_id=str(target_user.pk),
                target_display=display,
                metadata={"is_admin": target_user.is_admin, "is_active": target_user.is_active},
            )
            return Response(
                {"detail": "Admin and inactive accounts cannot be impersonated."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tokens = make_jwt_for_user(
            target_user, request=request, parent=parent,
            mfa_verified=request.auth.get(MFA_VERIFIED_CLAIM) is True,
        )

        _record(
            request,
            summary=f"Issued impersonation token for {display}.",
            target=target_user,
            target_id=str(target_user.pk),
            target_display=display,
            metadata={"impersonated_by": request.user.id},
        )

        response = Response(
            {
                "impersonated_user": UserSerializer(target_user).data,
                "impersonator": UserSerializer(request.user).data,
            },
            status=status.HTTP_200_OK,
        )
        response["X-OpenZEV-Session"] = str(request.browser_session.handle)
        # Park the caller's current tokens in the backup cookies so
        # stop-impersonation can restore them, then overwrite the main pair.
        current_access = read_cookie(request, ACCESS_COOKIE)
        current_refresh = read_cookie(request, REFRESH_COOKIE)
        if current_access and current_refresh and not request.headers.get("Authorization"):
            set_auth_cookies(
                request,
                response,
                access=current_access,
                refresh=current_refresh,
                access_cookie=ADMIN_ACCESS_COOKIE,
                refresh_cookie=ADMIN_REFRESH_COOKIE,
            )
        set_auth_cookies(request, response, **tokens)
        return response


class StopAuthentication(CookieJWTAuthentication):
    # A stale issuer may reach only this cleanup handler. Restoration always
    # rechecks both accounts, both login records and the exact parked refresh.
    ending_impersonation = True


class StopImpersonationView(APIView):
    """End impersonation and refresh the original session.

    Requires the impersonated user's authentication, not admin permissions.
    The parked refresh must belong to the impersonator's ordinary session.
    A failed restore clears cookies. Late reuse also retires the exact parked login.
    """

    permission_classes = [IsAuthenticated]
    authentication_classes = [StopAuthentication, ApiKeyAuthentication]

    @extend_schema(request=None, responses={200: dict, 400: SessionRejectionSerializer})
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        impersonator_id = impersonator_of(request.auth)
        if not impersonator_id:
            return Response(
                {"detail": "No active impersonation session."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        accounts = locked_users(request.auth)
        child = live_session(request.auth, accounts.get(str(request.user.pk)), lock=True)
        admin_refresh = read_cookie(request, ADMIN_REFRESH_COOKIE) or ""
        try:
            if not child or not child.parent_id:
                raise TokenError("The impersonation ended.")
            tokens = rotate_refresh(admin_refresh, expected_parent=child.parent)
        except (TokenError, ValidationError, AuthenticationFailed, User.DoesNotExist):
            response = Response(EXPIRED_IMPERSONATION, status=status.HTTP_400_BAD_REQUEST)
            clear_auth_cookies(response)
        else:
            response = Response({"detail": "Impersonation ended."})
            response["X-OpenZEV-Session"] = str(child.parent.handle)
            set_auth_cookies(request, response, **tokens)

        if child:
            child.delete()
        impersonated = request.user
        display = impersonated.email or impersonated.username

        record_audit_event(
            request=request,
            action_category=AuditActionCategory.AUTH,
            action_type="impersonation.end",
            target_type="accounts.User",
            target=impersonated,
            target_id=str(impersonated.pk),
            target_display=display,
            summary=f"Ended impersonation of {display}.",
            metadata={"impersonated_by": impersonator_id},
        )

        clear_auth_cookies(response, access_cookie=ADMIN_ACCESS_COOKIE, refresh_cookie=ADMIN_REFRESH_COOKIE)
        return response
