"""OAuth 2.0 / OIDC: provider configuration, login, account linking, unlinking.

Split out of ``accounts.views`` because it is both the largest single concern in
that module and the one with its own threat model — it validates CSRF state,
talks to third-party HTTP endpoints, auto-provisions local accounts, and builds
redirects back to the frontend (see the CWE-601 note in ``oauth_callback``).
"""

import hashlib
import json
import logging
import re
import secrets
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, urlencode, urlsplit
from uuid import UUID

from django.conf import settings
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import urlsafe_base64_encode
from django.utils.text import slugify
from django.views.decorators.debug import sensitive_variables
from config.logging import Event
from config.net import ProxyRequiredError, build_pinned_opener, resolve_destination
from drf_spectacular.utils import inline_serializer
from rest_framework import exceptions, generics, serializers, status
from rest_framework.decorators import api_view, parser_classes, permission_classes, schema, throttle_classes
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import build_diff, build_instance_snapshot, record_audit_event

from . import mfa, notifications, privileged_mfa, reauth
from .authentication import CookieJWTAuthentication
from .api_keys import hash_secret
from .cookies import (
    OAUTH_BINDING_COOKIE,
    oauth_exchange_cookie_name,
    read_cookie,
    set_oauth_binding_cookie,
    set_oauth_exchange_cookie,
)
from .jwt_utils import is_participant_link_session
from .session_revocation import lock_current_session
from .sign_in import SignInMethod, complete_sign_in, sign_in_payload
from .throttling import AuthOAuthExchangeThrottle, AuthOAuthInitiateThrottle
from .models import (
    BrowserSession,
    OAuthExchangeCode,
    OAuthProvider,
    OAuthState,
    SocialAccount,
    User,
    UserRole,
    oauth_url_has_verifier,
)
from .permissions import IsAdmin, SignInCsrf
from .schema import RequiredJsonBody, sign_in_schema
from .serializers import (
    OAuthProviderPublicSerializer,
    OAuthProviderSerializer,
    SocialAccountSerializer,
)

logger = logging.getLogger(__name__)
MAX_OAUTH_RESPONSE_BYTES = 1024 * 1024

#: Provider config fields worth diffing on update. ``client_secret`` is
#: deliberately absent — ``redact_metadata`` would strip it from the diff
#: anyway, so a rotation is reported as a boolean instead of a redacted key
#: that silently vanishes.
PROVIDER_TRACKED_FIELDS = (
    "name",
    "client_id",
    "authorization_url",
    "token_url",
    "userinfo_url",
    "redirect_url",
    "scope",
    "enabled",
    "require_mfa_claim",
    "trust_missing_email_verified",
)


def _provider_changes(provider: OAuthProvider, before: dict | None = None) -> dict:
    after = build_instance_snapshot(provider, PROVIDER_TRACKED_FIELDS)
    changes = build_diff(before, after, PROVIDER_TRACKED_FIELDS)
    # Compare first so a query-only edit stays visible even when both sides are masked.
    for field, sides in changes.items():
        if field.endswith("_url"):
            for side, url in sides.items():
                if url and oauth_url_has_verifier(url):
                    sides[side] = url.partition("?")[0] + "?[redacted]"
    return changes


def _record_auth_event(request, *, action_type, summary, event_status=AuditEventStatus.SUCCESS,
                       user=None, metadata=None):
    """Record an OAuth flow event.

    The callback is an unauthenticated view, so ``request.user`` is anonymous
    for most of these; the account the flow concerns is passed explicitly and
    becomes the target rather than the actor.
    """
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.AUTH,
        action_type=action_type,
        target_type="accounts.User",
        target=user,
        target_id=str(user.pk) if user else "",
        target_display=(user.email or user.username) if user else "",
        summary=summary,
        status=event_status,
        metadata=metadata,
    )


def _record_login_failure(request, provider_slug: str, reason: str) -> None:
    """Keep ordinary consent cancellations and bare callback requests out of the audit trail."""
    _record_auth_event(
        request,
        action_type="oauth.login_failed",
        summary=f"OAuth login via {provider_slug} failed: {reason}.",
        event_status=AuditEventStatus.FAILED,
        metadata={"provider": provider_slug, "reason": reason},
    )


def _record_provider_event(request, *, action_type, provider, summary, changes=None, metadata=None):
    """Record a change to an identity provider's configuration.

    GOVERNANCE rather than AUTH, matching how the other admin-only
    configuration endpoints are audited: repointing ``token_url`` or rotating
    ``client_secret`` redirects authentication itself, so it belongs in the
    same trail as the other privileged config changes.
    """
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.GOVERNANCE,
        action_type=action_type,
        target_type="accounts.OAuthProvider",
        target=provider,
        target_id=str(provider.pk),
        target_display=provider.name,
        summary=summary,
        changes=changes,
        metadata=metadata,
    )


def _generate_username_from_email(email: str) -> str:
    """Derive a unique, safe username from an email address."""
    base = slugify(email.split("@")[0])[:30] or "user"
    candidate = base
    counter = 1
    while User.objects.filter(username=candidate).exists():
        candidate = f"{base}{counter}"
        counter += 1
    return candidate


def _claim_for_audit(value):
    """Keep the audit trail small: a provider can send any JSON in ``email_verified``."""
    return value if value is None or isinstance(value, bool) else str(value)[:32]


class _NoOAuthRedirects(urllib.request.HTTPRedirectHandler):
    """Refuse redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(newurl or req.full_url, code, msg, headers, fp)


def _open_oauth_json(req: urllib.request.Request) -> dict:
    """Validate the endpoint, refuse redirects, and read a bounded JSON object."""
    req.destination = resolve_destination(
        req.full_url,
        allowed_schemes={"https", "http"} if settings.DEBUG else {"https"},
        allow_private=settings.OAUTH_ALLOW_PRIVATE_HOSTS,
    )
    opener = build_pinned_opener(_NoOAuthRedirects)
    with opener.open(req, timeout=10) as resp:
        payload = resp.read(MAX_OAUTH_RESPONSE_BYTES + 1)
    if len(payload) > MAX_OAUTH_RESPONSE_BYTES:
        raise ValueError("OAuth response exceeds the size limit.")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("OAuth response must be a JSON object.")
    return data


@sensitive_variables("code", "code_verifier", "body")
def _exchange_code_for_tokens(provider: OAuthProvider, code: str, code_verifier: str) -> dict:
    """Call the provider's token endpoint and return the parsed JSON response."""
    if oauth_url_has_verifier(provider.token_url):  # Includes providers saved before PKCE.
        raise ValueError("The token URL must not supply a code verifier.")
    body = urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": code_verifier,
        "redirect_uri": provider.redirect_url,
        "client_id": provider.client_id,
        "client_secret": provider.client_secret,
    }).encode()
    return _open_oauth_json(urllib.request.Request(
        provider.token_url,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        method="POST",
    ))


def _fetch_user_info(provider: OAuthProvider, access_token: str) -> dict:
    """Fetch user profile from the provider's userinfo endpoint."""
    return _open_oauth_json(urllib.request.Request(
        provider.userinfo_url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
    ))


def _parse_user_info(data: dict) -> tuple[str, str, str, str]:
    """Validate the identity and profile fields used locally; retain raw extra_data."""
    uid = data.get("sub")
    if uid is None or uid == "":
        uid = data.get("id")
        if uid is not None and not isinstance(uid, str) and type(uid) is not int:
            raise ValueError("OAuth id must be a string or integer.")
    elif not isinstance(uid, str):
        raise ValueError("OAuth sub must be a string.")
    uid = "" if uid is None else str(uid)
    if len(uid) > SocialAccount._meta.get_field("uid").max_length or (uid and not uid.strip()):
        raise ValueError("Invalid OAuth identifier length.")

    profile = []
    for claim, field in (("email", "email"), ("given_name", "first_name"), ("family_name", "last_name")):
        value = data.get(claim)
        value = "" if value is None else value
        if not isinstance(value, str) or len(value) > User._meta.get_field(field).max_length:
            raise ValueError(f"Invalid OAuth {claim} type or length.")
        if claim == "email":
            value = value.strip().lower()
            if len(value) > User._meta.get_field(field).max_length:
                raise ValueError("Invalid OAuth email length.")
            if value:
                validate_email(value)
        profile.append(value)
    return uid, *profile


# ── admin CRUD ────────────────────────────────────────────────────────────────

class OAuthProviderListCreateView(generics.ListCreateAPIView):
    """Admin: list and create OAuth provider configurations."""
    queryset = OAuthProvider.objects.all().order_by("name")
    serializer_class = OAuthProviderSerializer
    permission_classes = [IsAdmin]

    @transaction.atomic
    def perform_create(self, serializer):
        reauth.require_admin(self.request)
        provider = serializer.save()
        _record_provider_event(
            self.request,
            action_type="oauth_provider.create",
            provider=provider,
            summary=f"Created OAuth provider {provider.name}.",
            changes=_provider_changes(provider),
        )


class OAuthProviderDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Admin: retrieve, update or delete an OAuth provider configuration."""
    queryset = OAuthProvider.objects.all()
    serializer_class = OAuthProviderSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        # Serialize blank edits with replacement and operator key rotation.
        rows = super().get_queryset()
        return rows.select_for_update() if self.request.method in ("PUT", "PATCH") else rows

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        reauth.require_admin(self.request)
        before = build_instance_snapshot(serializer.instance, PROVIDER_TRACKED_FIELDS)
        provider = serializer.save()
        _record_provider_event(
            self.request,
            action_type="oauth_provider.update",
            provider=provider,
            summary=f"Updated OAuth provider {provider.name}.",
            changes=_provider_changes(provider, before),
            metadata={"client_secret_rotated": serializer.secret_rotated},
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        reauth.require_admin(self.request)
        provider_id = str(instance.pk)
        name = instance.name
        linked_accounts = instance.social_accounts.count()
        instance.delete()
        record_audit_event(
            request=self.request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="oauth_provider.delete",
            target_type="accounts.OAuthProvider",
            target_id=provider_id,
            target_display=name,
            summary=f"Deleted OAuth provider {name}.",
            metadata={"unlinked_social_accounts": linked_accounts},
        )


# ── public provider list ──────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([AllowAny])
def oauth_providers_public(request):
    """Return enabled OAuth providers (no secrets). Used by the login page."""
    providers = OAuthProvider.objects.filter(enabled=True)
    return Response(OAuthProviderPublicSerializer(providers, many=True).data)


# ── initiate login / link ─────────────────────────────────────────────────────

def _browser_binding(provider: OAuthProvider, state_token: str, cookie: str) -> str:
    context = json.dumps([
        state_token, cookie, provider.pk, provider.name, provider.client_id,
        provider.authorization_url, provider.token_url, provider.userinfo_url, provider.redirect_url,
    ])
    digest = salted_hmac("accounts.oauth.binding.v1", context, algorithm="sha256").digest()
    # Old workers expect a hex digest and must also reject new attempts.
    return "S256." + urlsafe_base64_encode(digest)


def _pkce_verifier(binding: str) -> str:
    """Derive 32 pseudorandom bytes per attempt without storing a redeemable secret (ADR 0067)."""
    digest = salted_hmac("accounts.oauth.pkce.v1", binding, algorithm="sha256").digest()
    return urlsafe_base64_encode(digest)


def _pkce_challenge(verifier: str) -> str:
    return urlsafe_base64_encode(hashlib.sha256(verifier.encode("ascii")).digest())


def _authorization_url(provider: OAuthProvider, state_token: str, challenge: str) -> str:
    """Retain provider query options without duplicating client-controlled parameters."""
    params = {
        "client_id": provider.client_id,
        "response_type": "code",
        "redirect_uri": provider.redirect_url,
        "scope": provider.scope,
        "state": state_token,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = urlsplit(provider.authorization_url)
    options = [
        (key, value) for key, value in parse_qsl(url.query, keep_blank_values=True)
        if key not in params and key.lower() != "code_verifier"
    ]
    return url._replace(query=urlencode([*options, *params.items()]), fragment="").geturl()


def _start_authorization(
    provider: OAuthProvider, *, user: User | None = None, from_participant_link: bool = False,
    linked_with_mfa: bool = False,
    login_id: UUID | None = None, approval: reauth.Approval | None = None,
) -> Response:
    state_token = secrets.token_urlsafe(32)
    cookie = secrets.token_urlsafe(32)
    binding = _browser_binding(provider, state_token, cookie)
    challenge = _pkce_challenge(_pkce_verifier(binding))
    state = OAuthState.objects.create(
        state=state_token, provider=provider, binding=binding, user=user,
        session_version=user.session_version if user else None, login_id=login_id,
        from_participant_link=from_participant_link, linked_with_mfa=linked_with_mfa,
    )
    if approval is not None:
        reauth.remember(_link_key(state.state_hash, provider), approval)
    response = Response({"redirect_url": _authorization_url(provider, state_token, challenge)})
    set_oauth_binding_cookie(response, cookie, max_age=int(OAuthState.TTL.total_seconds()))
    return response


@sign_in_schema(request={"application/json": {"type": "object", "example": {}}})
@api_view(["POST"])
@schema(RequiredJsonBody())
@permission_classes([SignInCsrf])
@parser_classes([JSONParser])
@throttle_classes([AuthOAuthInitiateThrottle])
def oauth_login_initiate(request, provider_slug: str):
    """Send an empty JSON object (``{}``) to get the provider authorization URL."""
    sign_in_payload(request)
    provider = get_object_or_404(OAuthProvider, name=provider_slug, enabled=True)
    return _start_authorization(provider)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def oauth_link_initiate(request, provider_slug: str):
    """Return the linking URL after locking and rechecking the requesting session."""
    provider = get_object_or_404(OAuthProvider, name=provider_slug, enabled=True)
    user = lock_current_session(request)
    return _start_authorization(
        provider, user=user, from_participant_link=is_participant_link_session(request.auth),
        linked_with_mfa=privileged_mfa.verified(request.auth),
        login_id=request.browser_session.pk, approval=reauth.require(request, user),
    )


# ── callback (browser-facing, redirects back to frontend) ────────────────────

def _link_key(state, provider):
    return f"link:{state}:{provider.pk}:{provider.updated_at}"


def _link_authorized(request, state, user, provider):
    # This is a plain Django GET. Require the same live access JWT in addition
    # to the separate browser binding, including after provider I/O.
    try:
        result = CookieJWTAuthentication().authenticate(request)
        return result and reauth.current(_link_key(state, provider), reauth.binding(user, result[1]))
    except exceptions.APIException:
        return False


def _lock_provider_revision(provider):
    """After locking the owner, hold the expected provider policy through the link write."""
    return OAuthProvider.objects.select_for_update().filter(
        pk=provider.pk, enabled=True, updated_at=provider.updated_at,
        require_mfa_claim=provider.require_mfa_claim, trust_missing_email_verified=provider.trust_missing_email_verified,
    ).exists()


def _upgrade_legacy_identity(social, user_info, email, *, trust_missing=False):
    social.from_participant_link = False
    if reauth.provider_proves_email(user_info, email, trust_missing=trust_missing):
        # Migrated identities may have no stored profile. Keep just the new
        # mailbox evidence needed to establish a first local credential.
        profile = social.extra_data if isinstance(social.extra_data, dict) else {}
        social.extra_data = {**profile, "email": email}
        # An omission trusted by policy must not become an explicit assertion.
        if "email_verified" in user_info:
            social.extra_data["email_verified"] = True
        else:
            social.extra_data.pop("email_verified", None)
    social.save(update_fields=["from_participant_link", "extra_data"])


def _binding_problem(request, state_obj: OAuthState, state_value: str) -> str | None:
    """Return the binding refusal reason, or ``None`` when it matches."""
    if not state_obj.binding.startswith("S256."):
        return "state_binding_unset"
    presented = read_cookie(request, OAUTH_BINDING_COOKIE)
    if not presented:
        return "state_binding_missing"
    expected = _browser_binding(state_obj.provider, state_value, presented)
    if not constant_time_compare(expected, state_obj.binding):
        return "state_not_bound"
    return None


@transaction.atomic
def _finish_link(request, state, provider_uid, user_info, frontend_url):
    provider = state.provider
    provider_slug = provider.name
    linking_user = User.objects.locked().filter(
        pk=state.user_id, is_active=True,
    ).first()
    if linking_user is None:
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=account_inactive")
    needs_proof = (
        privileged_mfa.enforcing() and privileged_mfa.privileged(linking_user)
        and (not state.linked_with_mfa or linking_user.must_change_password)
    )
    if needs_proof:
        _record_auth_event(
            request, action_type="oauth.link_refused", user=linking_user,
            summary="Refused OAuth linking: authorizing session no longer sufficient.",
            event_status=AuditEventStatus.DENIED,
            metadata={"provider": provider_slug, "reason": "privileged_mfa_required"},
        )
        return HttpResponseRedirect(f"{frontend_url}/account?oauth_error=privileged_mfa_required")
    login = BrowserSession.objects.select_for_update().filter(
        pk=state.login_id, user=linking_user, version=linking_user.session_version, parent=None,
    ).first()
    if (linking_user.must_change_password or state.session_version is None
            or state.session_version != linking_user.session_version or not login
            or login.deadline <= timezone.now()):
        _record_auth_event(
            request, action_type="oauth.link_refused", user=linking_user,
            summary="Refused OAuth linking: authorizing session revoked.",
            event_status=AuditEventStatus.DENIED,
            metadata={"provider": provider_slug, "reason": "session_revoked"},
        )
        return HttpResponseRedirect(f"{frontend_url}/account?oauth_error=session_revoked")
    if state.from_participant_link and not reauth.provider_proves_email(user_info, linking_user.email):
        _record_auth_event(
            request, action_type="oauth.link_refused", user=linking_user,
            summary="Refused participant-session OAuth linking: account email not verified.",
            event_status=AuditEventStatus.DENIED,
            metadata={"provider": provider_slug, "reason": "email_not_verified"},
        )
        return HttpResponseRedirect(f"{frontend_url}/account?oauth_error=email_not_verified")
    if not _lock_provider_revision(provider) or not _link_authorized(request, state.state_hash, linking_user, provider):
        _record_auth_event(
            request, action_type="oauth.link_refused", user=linking_user,
            summary="Refused OAuth linking without current verification.",
            event_status=AuditEventStatus.DENIED,
            metadata={"provider": provider_slug, "reason": "reauth_expired"},
        )
        return HttpResponseRedirect(f"{frontend_url}/account?oauth_error=session_revoked")
    social, created = SocialAccount.objects.get_or_create(
        provider=provider,
        uid=provider_uid,
        defaults={"user": linking_user, "extra_data": user_info},
    )
    if social.user_id != linking_user.pk:
        # The provider account is already linked to a different user
        _record_auth_event(
            request,
            action_type="oauth.link_refused",
            summary=f"Refused to link an OAuth identity to {linking_user.email or linking_user.username}: already linked to another account.",
            event_status=AuditEventStatus.DENIED,
            user=linking_user,
            metadata={"provider": provider_slug, "reason": "already_linked_other"},
        )
        return HttpResponseRedirect(
            f"{frontend_url}/account?oauth_error=already_linked_other"
        )
    if created or social.from_participant_link:
        transaction.on_commit(lambda: notifications.notify(linking_user, "login_linked", detail=provider_slug, request=request))
    if social.from_participant_link:
        _upgrade_legacy_identity(social, user_info, linking_user.email)
    if created:
        _record_auth_event(
            request,
            action_type="oauth.link",
            summary=f"Linked OAuth identity from {provider_slug} to {linking_user.email or linking_user.username}.",
            user=linking_user,
            metadata={"provider": provider_slug},
        )
    return HttpResponseRedirect(f"{frontend_url}/account?oauth_linked=true")

def oauth_callback(request, provider_slug: str):
    """Plain Django view because the provider callback redirects to the frontend."""
    frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:5173").rstrip("/")
    error = request.GET.get("error")
    code = request.GET.get("code")
    state_value = request.GET.get("state")
    state_obj = None
    if state_value and len(state_value) <= 64 and state_value.isascii() and state_value.isprintable():
        state_obj = OAuthState.objects.select_related("provider", "user").filter(
            state_hash=hash_secret(state_value), provider__name=provider_slug,
        ).first()
    if error or not code or not state_value:
        if state_obj is not None and _binding_problem(request, state_obj, state_value) is None:
            deleted, _ = state_obj.delete()
            if deleted and error == "invalid_request" and state_obj.is_valid():
                _record_login_failure(request, provider_slug, "provider_invalid_request")
        # Never reflect the provider-supplied error in the redirect (CWE-601).
        slug = "provider_error" if error else "missing_params"
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error={slug}")

    # Only the winner of this DELETE may reconstruct a verifier. Check the
    # deadline after any lock wait and never hold a lock across provider I/O.
    if state_obj is None or not OAuthState.objects.filter(pk=state_obj.pk).delete()[0]:
        # No matching in-flight request: a replayed, forged or cross-provider
        # state. The clearest CSRF signal this flow produces.
        _record_login_failure(request, provider_slug, "invalid_state")
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=invalid_state")

    if not state_obj.is_valid():
        _record_login_failure(request, provider_slug, "state_expired")
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=state_expired")

    binding_problem = _binding_problem(request, state_obj, state_value)
    if binding_problem is not None:
        _record_login_failure(request, provider_slug, binding_problem)
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=invalid_state")

    if not state_obj.provider.enabled:
        _record_login_failure(request, provider_slug, "provider_disabled")
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=invalid_state")

    linking_user = state_obj.user
    linking = linking_user is not None or state_obj.session_version is not None
    provider = state_obj.provider
    return_page = "account" if linking else "login"

    # Avoid exchanging a code under changed settings or after confirmation expired.
    # The locked write checks the full binding again after provider I/O.
    if linking_user and not reauth.pending(_link_key(state_obj.state_hash, provider)):
        _record_auth_event(
            request, action_type="oauth.link_refused", user=linking_user,
            summary="Refused OAuth linking without current verification.",
            event_status=AuditEventStatus.DENIED,
            metadata={"provider": provider_slug, "reason": "reauth_expired"},
        )
        return HttpResponseRedirect(f"{frontend_url}/account?oauth_error=session_revoked")

    # Exchange authorisation code for tokens and fetch user profile
    failure_stage = "oauth_token_request"
    try:
        token_data = _exchange_code_for_tokens(provider, code, _pkce_verifier(state_obj.binding))
        failure_stage = "oauth_token_response"
        if "error" in token_data:
            raise ValueError("OAuth token request refused.")
        access_token = token_data.get("access_token")
        if not isinstance(access_token, str) or not access_token.strip():
            raise ValueError("OAuth access_token must be a nonempty string.")
        failure_stage = "oauth_userinfo"
        user_info = _fetch_user_info(provider, access_token)
        provider_uid, email, first_name, last_name = _parse_user_info(user_info)
    except Exception as exc:
        if isinstance(exc, ProxyRequiredError):
            logger.error(Event.OAUTH_EXCHANGE_FAILED, extra={"error_code": "proxy_required"})
        else:
            # A provider or transport error can include the token request body.
            extra = {"exception_class": type(exc), "error_code": failure_stage}
            if isinstance(exc, urllib.error.HTTPError):
                extra["status"] = exc.code
            logger.error(Event.OAUTH_EXCHANGE_FAILED, extra=extra)
        _record_login_failure(request, provider_slug, "token_exchange_failed")
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=token_exchange_failed")

    if not provider_uid:
        _record_login_failure(request, provider_slug, "missing_uid")
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=missing_uid")

    if not OAuthProvider.objects.filter(pk=provider.pk, enabled=True, updated_at=provider.updated_at).exists():
        _record_login_failure(request, provider_slug, "invalid_state")
        return HttpResponseRedirect(f"{frontend_url}/{return_page}?oauth_error=invalid_state")
    if provider.require_mfa_claim and not mfa.amr_satisfies_mfa(user_info.get("amr")):
        # Spec 2026-09-two-factor-authentication.md §5.4 (door 4): this flag
        # never substitutes for local MFA on privileged sign-ins.
        target = linking_user
        if not linking:
            known = SocialAccount.objects.select_related("user").filter(provider=provider, uid=provider_uid).first()
            target = known.user if known else None
        _record_auth_event(
            request, action_type="oauth.login_failed",
            summary=f"Provider {provider_slug} did not assert a second factor.",
            event_status=AuditEventStatus.DENIED, user=target,
            metadata={"provider": provider_slug, "reason": "mfa_claim_missing"},
        )
        return HttpResponseRedirect(f"{frontend_url}/{return_page}?oauth_error=mfa_claim_missing")

    if linking:
        return _finish_link(request, state_obj, provider_uid, user_info, frontend_url)

    # ── Login flow: find or create the local user ─────────────────────────
    try:
        social = SocialAccount.objects.select_related("user").get(
            provider=provider, uid=provider_uid
        )
        user = social.user
    except SocialAccount.DoesNotExist:
        social = None
        if not email:
            _record_login_failure(request, provider_slug, "no_email")
            return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=no_email")

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            trusted_missing_claim = provider.trust_missing_email_verified and "email_verified" not in user_info
            if not trusted_missing_claim and user_info.get("email_verified") is not True:
                _record_auth_event(
                    request,
                    action_type="oauth.provision_refused",
                    summary="Refused to provision an OAuth account because the provider did not verify the email.",
                    event_status=AuditEventStatus.DENIED,
                    metadata={"provider": provider_slug, "reason": "email_not_verified", "email_verified": _claim_for_audit(user_info.get("email_verified"))},
                )
                return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=email_not_verified")
            user = None
        else:
            # Matching even a verified mailbox cannot replace the account's
            # existing credentials. Only explicit linking may add a login.
            if user_info.get("email_verified") is not True:
                logger.warning(
                    "Refused OAuth account takeover: provider %s asserted unverified email for an existing user",
                    provider_slug,
                )
                _record_auth_event(
                    request,
                    action_type="oauth.link_refused",
                    summary="Refused to link an OAuth identity to an existing account: email not verified by the provider.",
                    event_status=AuditEventStatus.DENIED,
                    user=user,
                    metadata={
                        "provider": provider_slug,
                        "reason": "email_not_verified",
                        "email_verified": _claim_for_audit(user_info.get("email_verified")),
                    },
                )
                return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=email_not_verified")
            _record_auth_event(
                request, action_type="oauth.link_refused", user=user,
                summary="An existing account requires explicit linking.",
                event_status=AuditEventStatus.DENIED,
                metadata={"provider": provider_slug, "reason": "link_required"},
            )
            return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=link_required")

    if user is not None and not user.is_active:
        # Valid provider credentials presented for a disabled account.
        _record_auth_event(
            request,
            action_type="oauth.login_failed",
            summary=f"OAuth login refused for {user.email or user.username}: account is inactive.",
            event_status=AuditEventStatus.DENIED,
            user=user,
            metadata={"provider": provider_slug, "reason": "account_inactive"},
        )
        return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=account_inactive")

    # Issue a short-lived exchange code for the frontend to convert to JWT
    exchange_code = secrets.token_urlsafe(32)
    with transaction.atomic():
        provisioned = user is None
        if provisioned:
            # Verified or explicitly trusted new accounts land on the lowest role.
            username = _generate_username_from_email(email)
            user = User.objects.create_user(
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                password=None,
                is_active=True,
                role=UserRole.USER,
            )
        else:
            current = User.objects.locked().filter(pk=user.pk, is_active=True).first()
            if current is None or current.session_version != user.session_version:
                return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=account_inactive")
            user = current
        # Older deployments could clear the legacy marker without saving
        # verified mailbox evidence. Repair only from a fresh matching claim.
        trust_missing = provider.trust_missing_email_verified
        refresh_mailbox = (
            social is not None and not user.has_usable_password()
            and reauth.provider_proves_email(user_info, user.email, trust_missing=trust_missing)
            and not reauth.provider_proves_email(social.extra_data, user.email, trust_missing=trust_missing)
        )
        if social is not None and (social.from_participant_link or refresh_mailbox):
            if not _lock_provider_revision(provider):
                return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=invalid_state")
            social = SocialAccount.objects.select_for_update().filter(
                pk=social.pk, user=user, provider=provider, uid=provider_uid,
            ).first()
            if social is None:
                _record_login_failure(request, provider_slug, "identity_removed")
                return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=identity_removed")
            trust_missing = provider.trust_missing_email_verified and not social.from_participant_link
            if not reauth.provider_proves_email(user_info, user.email, trust_missing=trust_missing):
                _record_login_failure(request, provider_slug, "email_not_verified")
                return HttpResponseRedirect(f"{frontend_url}/login?oauth_error=email_not_verified")
            if not user.must_change_password:
                _upgrade_legacy_identity(social, user_info, user.email, trust_missing=trust_missing)
        elif provisioned:
            SocialAccount.objects.create(
                provider=provider, uid=provider_uid, user=user, extra_data=user_info,
            )
            _record_auth_event(
                request,
                action_type="oauth.provision",
                summary=f"Provisioned a new account for {user.email} from {provider_slug}.",
                user=user,
                metadata={"provider": provider_slug, "role": user.role},
            )
        OAuthExchangeCode.objects.create(code=exchange_code, user=user)
    _record_auth_event(
        request,
        action_type="oauth.login",
        summary=f"Provider authenticated {user.email or user.username} via {provider_slug}.",
        user=user,
        metadata={"provider": provider_slug},
    )
    response = HttpResponseRedirect(f"{frontend_url}/oauth/callback?code={exchange_code}")
    set_oauth_exchange_cookie(response, exchange_code, max_age=int(OAuthExchangeCode.TTL.total_seconds()))
    return response


# ── token exchange ────────────────────────────────────────────────────────────

@sign_in_schema(request=inline_serializer("OAuthExchangeRequest", fields={"code": serializers.CharField()}))
@api_view(["POST"])
@permission_classes([SignInCsrf])
@parser_classes([JSONParser])
@throttle_classes([AuthOAuthExchangeThrottle])
def oauth_token_exchange(request):
    """
    Exchange a short-lived OAuth exchange code for JWT tokens.

    Keep the signed HttpOnly cookie set by the provider callback. Exchange the code
    in the same browser within 60 seconds, using its CSRF cookie and header.
    """
    code = sign_in_payload(request).get("code")
    if not isinstance(code, str) or not (code := code.strip()):
        return Response({"detail": "code is required."}, status=status.HTTP_400_BAD_REQUEST)

    # Validate format before touching the DB: exchange codes are
    # URL-safe base64 tokens (alphanumeric + - and _), max 64 chars.
    if not re.fullmatch(r'[A-Za-z0-9_\-]{10,64}', code):
        return Response({"detail": "Invalid or expired code."}, status=status.HTTP_400_BAD_REQUEST)

    invalid = Response({"detail": "Invalid or expired code."}, status=status.HTTP_400_BAD_REQUEST)
    # The SPA auto-submits the URL code with its own CSRF token. Require
    # proof that this browser also received the validated provider callback.
    if request.get_signed_cookie(
        oauth_exchange_cookie_name(code), default=None, max_age=int(OAuthExchangeCode.TTL.total_seconds()),
    ) != "1":
        return invalid
    code_hash = hash_secret(code)
    owner = OAuthExchangeCode.objects.filter(code_hash=code_hash).values("user_id").first()
    if owner is None:
        return invalid

    # Match revocation's user-first lock order; consume and mint in one transaction.
    with transaction.atomic():
        user = User.objects.locked().filter(pk=owner["user_id"], is_active=True).first()
        if user is None:
            return invalid
        exchange = OAuthExchangeCode.objects.select_for_update().filter(code_hash=code_hash, user=user).first()
        if exchange is None:
            return invalid
        expired = not exchange.is_valid()
        exchange.delete()
        if expired:
            return Response({"detail": "Code has expired."}, status=status.HTTP_400_BAD_REQUEST)
        return complete_sign_in(request, user, method=SignInMethod.OAUTH, local_mfa=mfa.LocalMfa.NOT_REQUIRED)


# ── social accounts (current user) ───────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def social_accounts_list(request):
    """List the OAuth social accounts linked to the current user."""
    accounts = SocialAccount.objects.filter(user=request.user).select_related("provider")
    return Response(SocialAccountSerializer(accounts, many=True).data)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def social_account_delete(request, pk: int):
    """Unlink a social account from the current user."""
    user = lock_current_session(request)
    account = get_object_or_404(SocialAccount, pk=pk, user=user)
    if not reauth.has_other_login(user, identity=account.pk):
        return Response({"code": "last_login_method", "detail": "Add another sign-in method first."}, status=409)
    reauth.require(request, user)
    provider_name = account.provider.name
    account.delete()
    transaction.on_commit(lambda: notifications.notify(user, "login_unlinked", detail=provider_name, request=request))
    _record_auth_event(
        request,
        action_type="oauth.unlink",
        summary=f"Unlinked OAuth identity from {provider_name} for {request.user.email or request.user.username}.",
        user=request.user,
        metadata={"provider": provider_name},
    )
    return Response(status=status.HTTP_204_NO_CONTENT)
