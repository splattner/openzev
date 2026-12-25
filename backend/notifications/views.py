import uuid

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.generics import GenericAPIView, ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.authentication import CookieJWTAuthentication
from accounts.jwt_utils import impersonator_of, is_participant_link_session
from config.api_errors import ApiErrorSerializer
from config.pagination import ContractPageNumberPagination
from zev.access import managed_zev_ids
from zev.models import Zev

from .metering import email_key
from .models import MeteringAlertState, Notification
from .serializers import MeteringAlertEmailSerializer, NotificationSerializer
from .visibility import visible_to


ZEV_FILTER = OpenApiParameter("zev", OpenApiTypes.UUID, description="Filter results to one ZEV.")


class NotificationPagination(ContractPageNumberPagination):
    page_size = 20


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class _Own:
    """The caller's own notifications, as far as they may still see them (``visibility.visible_to``)."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        queryset = visible_to(self.request.user).select_related("zev")
        zev = self.request.query_params.get("zev")
        if zev:
            queryset = queryset.filter(zev_id=zev) if _is_uuid(zev) else queryset.none()
        return queryset


@extend_schema(parameters=[OpenApiParameter("unread", bool, default=False), ZEV_FILTER])
class NotificationListView(_Own, ListAPIView):
    """The caller's notifications, newest first."""

    pagination_class = NotificationPagination

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("unread", "").lower() in {"1", "true", "yes"}:
            queryset = queryset.filter(read_at__isnull=True)
        return queryset


class NotificationUnreadCountView(_Own, GenericAPIView):
    @extend_schema(
        parameters=[ZEV_FILTER],
        responses=inline_serializer("NotificationUnreadCount", {"count": serializers.IntegerField(min_value=0)}),
    )
    def get(self, request):
        """Count the caller's visible unread notifications."""
        return Response({"count": self.get_queryset().filter(read_at__isnull=True).count()})


class NotificationReadView(_Own, GenericAPIView):
    @extend_schema(parameters=[ZEV_FILTER], request=None, responses={200: NotificationSerializer})
    def post(self, request, pk):
        """Mark a visible notification as read and return it."""
        notification = get_object_or_404(self.get_queryset(), pk=pk)
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(self.get_serializer(notification).data)


class NotificationReadAllView(_Own, GenericAPIView):
    @extend_schema(
        parameters=[ZEV_FILTER],
        request=None,
        responses=OpenApiResponse(
            inline_serializer("NotificationsReadAll", {"updated": serializers.IntegerField(min_value=0)}),
            description="Number of notifications marked as read.",
        ),
    )
    def post(self, request):
        """Mark the caller's visible unread notifications as read."""
        ids = list(self.get_queryset().filter(read_at__isnull=True).values_list("pk", flat=True))
        updated = Notification.objects.filter(pk__in=ids, read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": updated})


class MeteringAlertEmailView(GenericAPIView):
    """Personal opt-in for this community."""

    authentication_classes = [CookieJWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = MeteringAlertEmailSerializer

    def get_community(self, request, zev_id, *, lock=False):
        communities = Zev.objects.filter(disabled_at=None)
        if lock:
            communities = communities.select_for_update(no_key=True)
        if impersonator_of(request.auth) or is_participant_link_session(request.auth):
            raise Http404
        zev = get_object_or_404(communities, pk=zev_id)
        if zev.pk not in managed_zev_ids(request.user):
            raise Http404
        return zev

    def get(self, request, zev_id):
        zev = self.get_community(request, zev_id)
        key = email_key(request.user)
        enabled = bool(key) and MeteringAlertState.objects.filter(
            zev=zev, recipient=request.user, email_key=key,
        ).exists()
        return Response({"enabled": enabled})

    @extend_schema(responses={200: MeteringAlertEmailSerializer, 400: ApiErrorSerializer})
    @transaction.atomic
    def put(self, request, zev_id):
        zev = self.get_community(request, zev_id, lock=True)
        serializer = self.get_serializer(data=request.data)
        key = email_key(request.user)
        if not serializer.is_valid() or (serializer.validated_data["enabled"] and not key):
            return Response({
                "code": "invalid_metering_alert_email",
                "detail": "Choose whether to receive alerts and check your account email address.",
            }, status=400)
        enabled = serializer.validated_data["enabled"]
        MeteringAlertState.objects.update_or_create(
            zev=zev, recipient=request.user, defaults={"email_key": key if enabled else ""},
        )
        return Response({"enabled": enabled})
