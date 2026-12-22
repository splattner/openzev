"""Session-only credential management and isolated bearer authentication for the price feed."""
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, mixins, serializers, viewsets
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from accounts.api_keys import default_api_key_expiry, generate_key, split_key, verify_secret
from accounts.authentication import CookieJWTAuthentication
from accounts.models import FeatureFlag
from accounts.permissions import NotWhileImpersonating
from accounts.session_revocation import lock_current_session
from accounts.throttling import InstrumentedRateThrottle
from audit.models import AuditActionCategory
from audit.services import record_audit_event
from tariffs.models import PRICE_FEED_NAMESPACE, PriceFeedToken
from zev import access
from zev.models import Participant, Zev


def _has_access(user, zev, participant_id):
    if not user.is_active or zev.disabled_at is not None:
        return False
    if participant_id is None:
        return access.can_view(user, zev)
    # Never fall back to a grant or another participant after the link ends.
    return Participant.objects.filter(
        access.live_participant_q(), pk=participant_id, zev=zev, user=user,
    ).exists()


class PriceFeedAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if len(header) != 2 or header[0].lower() != b"bearer" or not header[1].isascii():
            return None
        parts = split_key(header[1].decode("ascii"), PRICE_FEED_NAMESPACE)
        if not parts:
            return None
        prefix, secret = parts
        invalid = exceptions.AuthenticationFailed("Invalid or revoked price feed token.")
        if not prefix.isalnum() or len(prefix) > 16 or not FeatureFlag.is_enabled(FeatureFlag.PRICE_FEED_ENABLED):
            raise invalid
        token = PriceFeedToken.objects.select_related("created_by", "zev").filter(prefix=prefix).first()
        now = timezone.now()
        if (
            token is None or not verify_secret(secret, token.hashed_key)
            or token.revoked_at is not None or (token.expires_at and token.expires_at <= now)
            or not _has_access(token.created_by, token.zev, token.participant_id)
        ):
            raise invalid
        if token.last_used_at is None or now - token.last_used_at >= settings.API_KEY_LAST_USED_RESOLUTION:
            PriceFeedToken.objects.filter(pk=token.pk).update(last_used_at=now)
        return AnonymousUser(), token


class PriceFeedScheme(OpenApiAuthenticationExtension):
    target_class = "tariffs.price_feed.tokens.PriceFeedAuthentication"
    name = "PriceFeedToken"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "description": "Price feed only (ozp_<prefix>_<secret>)."}


class HasPriceFeedToken(BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.auth, PriceFeedToken)


class PriceFeedThrottle(InstrumentedRateThrottle):
    scope = "price_feed"

    def get_cache_key(self, request, view):
        token = getattr(request, "auth", None)
        if not isinstance(token, PriceFeedToken):
            return None
        return self.cache_format % {"scope": self.scope, "ident": str(token.pk)}


class PriceFeedTokenInput(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    zev = serializers.UUIDField()
    participant = serializers.UUIDField(required=False, allow_null=True)
    expires_at = serializers.DateTimeField(default=default_api_key_expiry, allow_null=True)

    def validate_expires_at(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("The expiry must be in the future.")
        return value


class IssuedPriceFeedTokenSerializer(serializers.ModelSerializer):
    token = serializers.CharField(read_only=True)

    class Meta:
        model = PriceFeedToken
        fields = ("id", "name", "zev", "participant", "prefix", "created_at", "expires_at", "last_used_at", "token")
        read_only_fields = fields


def _audit(request, token, action):
    verb = {"create": "Created", "revoke": "Revoked"}[action]
    record_audit_event(
        request=request, action_category=AuditActionCategory.AUTH, action_type=f"price_feed_token.{action}",
        target_type="tariffs.PriceFeedToken", target=token, target_id=str(token.pk),
        target_display=token.name, zev=token.zev, summary=f"{verb} price feed token '{token.name}'.",
        metadata={"prefix": token.prefix, "expires_at": token.expires_at},
    )


@method_decorator(never_cache, name="dispatch")
class PriceFeedTokenViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated, NotWhileImpersonating]
    impersonation_exempt_actions = frozenset({"destroy"})
    serializer_class = PriceFeedTokenInput
    lookup_value_converter = "uuid"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PriceFeedToken.objects.none()
        tokens = PriceFeedToken.objects.filter(revoked_at__isnull=True)
        return tokens if self.request.user.is_admin else tokens.filter(created_by=self.request.user)

    @extend_schema(request=PriceFeedTokenInput, responses={201: IssuedPriceFeedTokenSerializer})
    @transaction.atomic
    def create(self, request):
        if not FeatureFlag.is_enabled(FeatureFlag.PRICE_FEED_ENABLED):
            raise Http404
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = lock_current_session(request)
        zev = Zev.objects.filter(pk=data["zev"]).first()
        participant_id = data.get("participant")
        if zev is None or not _has_access(user, zev, participant_id):
            raise serializers.ValidationError({"zev": "This price feed scope is unavailable."})

        secret, prefix, hashed_key = generate_key(PRICE_FEED_NAMESPACE)
        token = PriceFeedToken.objects.create(
            name=data["name"], zev=zev, created_by=user, participant_id=participant_id,
            prefix=prefix, hashed_key=hashed_key, expires_at=data["expires_at"],
        )
        _audit(request, token, "create")
        return Response({**IssuedPriceFeedTokenSerializer(token).data, "token": secret}, status=201)

    @transaction.atomic
    def perform_destroy(self, instance):
        if PriceFeedToken.objects.filter(pk=instance.pk, revoked_at__isnull=True).update(revoked_at=timezone.now()):
            _audit(self.request, instance, "revoke")
