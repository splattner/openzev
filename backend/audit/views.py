from datetime import date

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import GenericAPIView, ListAPIView, RetrieveAPIView
from rest_framework.permissions import BasePermission
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from accounts.throttling import ApiKeyRateThrottle, AuditListThrottle
from allocation.validity import period_end_exclusive_dt, period_start_dt
from config.api_errors import ApiErrorSerializer
from zev import access
from zev.models import Zev

from .models import AuditActionCategory, AuditEvent
from .serializers import (
    AuditEventExportSerializer,
    AuditEventFilterSerializer,
    AuditEventSerializer,
    AuditFilterOptionsSerializer,
)
from .services import record_audit_event

AUDIT_EXPORT_LIMIT = 5000


class CanViewAuditEvents(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        # Managers and viewers see the trail of the ZEVs they hold (#761).
        return (
            request.user.is_admin
            or bool(access.viewable_zev_ids(request.user))
        )


class BaseAuditEventView:
    permission_classes = [CanViewAuditEvents]
    serializer_class = AuditEventSerializer

    def _base_queryset(self):
        queryset = AuditEvent.objects.select_related("actor_user", "zev")
        if self.request.user.is_admin:
            return queryset
        return queryset.filter(zev_id__in=access.viewable_zev_ids(self.request.user))


class FilteredAuditEventView(BaseAuditEventView):
    throttle_classes = [ApiKeyRateThrottle, AuditListThrottle]

    def get_filters(self):
        filter_serializer = AuditEventFilterSerializer(data=self.request.query_params)
        filter_serializer.is_valid(raise_exception=True)
        return filter_serializer.validated_data

    def filtered_queryset(self, filters):
        queryset = self._base_queryset()
        if "actor_user" in filters:
            queryset = queryset.filter(actor_user_id=filters["actor_user"])
        if "zev" in filters:
            queryset = queryset.filter(zev_id=filters["zev"])
        if "action_category" in filters:
            queryset = queryset.filter(action_category=filters["action_category"])
        if "action_type" in filters:
            queryset = queryset.filter(action_type=filters["action_type"])
        if "target_type" in filters:
            queryset = queryset.filter(target_type=filters["target_type"])
        if "target_id" in filters:
            queryset = queryset.filter(target_id=filters["target_id"])
        if "status" in filters:
            queryset = queryset.filter(status=filters["status"])
        # The extreme dates are open bounds. Their UTC midnights can overflow.
        if filters.get("date_from", date.min) > date.min:
            queryset = queryset.filter(created_at__gte=period_start_dt(filters["date_from"]))
        if filters.get("date_to", date.max) < date.max:
            queryset = queryset.filter(created_at__lt=period_end_exclusive_dt(filters["date_to"]))

        query = filters.get("q")
        if query:
            queryset = queryset.filter(
                Q(summary__icontains=query)
                | Q(target_display__icontains=query)
                | Q(action_type__icontains=query)
            )

        return queryset


class AuditEventListView(FilteredAuditEventView, ListAPIView):
    def get_queryset(self):
        return self.filtered_queryset(self.get_filters())


class AuditEventExportView(FilteredAuditEventView, GenericAPIView):
    http_method_names = ["get", "options"]
    serializer_class = AuditEventExportSerializer
    pagination_class = None
    renderer_classes = [JSONRenderer]

    @extend_schema(
        description=(
            f"Download up to {AUDIT_EXPORT_LIMIT} matching audit events as JSON, newest first. "
            "Non-admins must supply zev. Date bounds include both Swiss calendar days."
        ),
        parameters=[AuditEventFilterSerializer],
        responses={
            200: AuditEventExportSerializer(many=True),
            400: OpenApiResponse(description="Invalid filters or missing community."),
            422: OpenApiResponse(ApiErrorSerializer, description="audit_export_limit_exceeded"),
            429: ApiErrorSerializer,
        },
    )
    def get(self, request):
        filters = self.get_filters()
        if "zev" not in filters and not request.user.is_admin:
            raise ValidationError({"zev": ["Select a community to export audit events."]})

        # Fetch one extra row to detect overflow without a count query.
        queryset = self.filtered_queryset(filters).select_related(None).only(*self.serializer_class.Meta.fields)
        events = list(queryset[:AUDIT_EXPORT_LIMIT + 1])
        if len(events) > AUDIT_EXPORT_LIMIT:
            return Response(
                {
                    "code": "audit_export_limit_exceeded",
                    "detail": f"Export up to {AUDIT_EXPORT_LIMIT} events. Narrow the date range or add filters.",
                    "params": {"limit": AUDIT_EXPORT_LIMIT},
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        data = self.get_serializer(events, many=True).data
        if events:
            # Record preparation after selecting the rows so the export never includes itself.
            metadata = {"event_count": len(events)}
            for key in ("date_from", "date_to", "action_category", "status"):
                if key in filters:
                    metadata[key] = filters[key]
            if filters.get("q"):
                metadata["has_search"] = True
            if filters.get("target_id"):
                metadata["has_target_id"] = True
            record_audit_event(
                request=request,
                zev=Zev.objects.only("pk").get(pk=filters["zev"]) if "zev" in filters else None,
                action_category=AuditActionCategory.SYSTEM,
                action_type="audit.export",
                target_type="audit.AuditEvent",
                summary="Prepared an audit log export.",
                metadata=metadata,
            )
        timestamp = timezone.now().strftime("%Y%m%dT%H%M%SZ")
        return Response(data, headers={
            "Content-Disposition": f'attachment; filename="audit-log-{timestamp}.json"',
            "Cache-Control": "private, no-store",
        })


class AuditEventDetailView(BaseAuditEventView, RetrieveAPIView):
    queryset = AuditEvent.objects.select_related("actor_user", "zev")

    def get_queryset(self):
        return self._base_queryset()


class AuditEventFilterOptionsView(BaseAuditEventView, GenericAPIView):
    """Derive filters from visible events to avoid exposing unrelated accounts."""

    serializer_class = AuditFilterOptionsSerializer
    pagination_class = None

    @extend_schema(responses=AuditFilterOptionsSerializer)
    def get(self, request, *args, **kwargs):
        queryset = self._base_queryset()
        zevs = (
            queryset.filter(zev__isnull=False)
            .values("zev_id", "zev__name")
            .distinct()
            .order_by("zev__name")
        )
        actors = (
            queryset.filter(actor_user__isnull=False)
            .values("actor_user_id", "actor_user__username")
            .distinct()
            .order_by("actor_user__username")
        )
        return Response(
            {
                "zevs": [{"id": str(zev["zev_id"]), "name": zev["zev__name"]} for zev in zevs],
                "actors": [
                    {"id": actor["actor_user_id"], "username": actor["actor_user__username"]}
                    for actor in actors
                ],
            }
        )
