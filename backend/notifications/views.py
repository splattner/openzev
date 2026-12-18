import uuid

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.generics import GenericAPIView, ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from config.pagination import ContractPageNumberPagination

from .models import Notification
from .serializers import NotificationSerializer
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
