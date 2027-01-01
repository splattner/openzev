import uuid
from functools import partial
from datetime import date as date_type, datetime, timedelta, timezone as dt_timezone

from allocation.errors import AllocationError
from allocation.read_model import CONSUMPTION_METER_TYPES, METER_DIRECTION_Q, PRODUCTION_METER_TYPES
from allocation.validity import business_tz, period_end_exclusive_dt, period_start_dt, period_window
from django.db import connection, transaction
from django.db.models import Case, Count, DateTimeField, Exists, F, Func, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import TruncDate, TruncDay, TruncHour, TruncMonth
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from accounts.permissions import HasZevAccess
from accounts.throttling import ApiKeyRateThrottle, ImportThrottle
from config.api_errors import ApiErrorSerializer
from config.query_params import parse_optional_date, parse_optional_uuid
from zev.models import Zev, Participant, MeteringPoint, MeteringPointAssignment
from notifications import producers as notification_producers

from .analysis_inputs import IncompatibleIntervals, InsufficientResolution, analysis_error
from .models import MeterReading, ImportLog, QuarantinedReading, ReadingResolution
from .savings import (
    SavingsEstimateSerializer, SavingsOptionsSerializer, SavingsParams, SavingsRange,
    savings_options, simulate_savings,
)
from .readings_csv import ReadingsCsvNegotiation, ReadingsCsvParams, readings_csv_response
from .deletion import (
    OVERWRITE_PROTECTED,
    QUARANTINE_REPLACE_PROTECTED,
    collect_deleted_slots,
    deletion_scope,
    protection_code,
)
from zev import access
from zev.scoping import ZevScopedQuerySetMixin, assert_zev_not_disabled
from zev.locks import lock_billing_inputs, lock_zev_key_share
from .serializers import (
    BulkDeleteImportsSerializer,
    ImportLogListSerializer,
    ImportLogSerializer,
    MeterReadingSerializer,
    QuarantinedReadingSerializer,
)
from .importers.csv_detect import detect_csv_settings
from .importers.csv_confirmation import PreviewChanged
from .importers.csv_units import ERRORS as CSV_UNIT_ERRORS
from .importers.csv_importer import FORMAT_PROFILES, ImportFileError, import_csv, preview_csv
from .importers.sdatch_importer import import_sdatch
from .analytics import (
    owner_dashboard_summary,
    participant_dashboard_summary,
    compute_hourly_profile,
    compute_data_quality_status,
)
from .supplementary.surfaces import attach_hourly_gross, attach_owner_gross, attach_participant_gross, window_for
from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import record_audit_event


def _validated_uuid(raw, field_name):
    """Validate the ID and keep its original value for comparisons and audit metadata."""
    parse_optional_uuid(raw, field_name)
    return raw or None


def _resolve_import_target_zev(request, *, for_write):
    """Validate required zev_id for import/preview.

    Returns ``(zev, reason, error_response)`` — reason is None on success and
    one of ``missing``/``invalid``/``not_found``/``forbidden``/``disabled``
    otherwise, so callers pick audit summaries without string-matching the
    response payload.
    The resolved ZEV is returned on ``forbidden`` and ``disabled`` so rejected
    attempts keep internal audit attribution (target object + id).
    """
    raw = request.data.get("zev_id")
    if not raw:
        return None, "missing", Response({"error": "zev_id is required."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        uuid.UUID(str(raw))
    except (ValueError, AttributeError, TypeError):
        return None, "invalid", Response({"error": "zev_id must be a valid UUID."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        zev = Zev.objects.get(pk=raw)
    except Zev.DoesNotExist:
        return None, "not_found", Response({"error": "ZEV not found."}, status=status.HTTP_404_NOT_FOUND)
    if not access.can_manage(request.user, zev):
        return zev, "forbidden", Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
    if for_write and not request.user.is_admin and zev.disabled_at is not None:
        return (
            zev,
            "disabled",
            Response(
                {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
                status=status.HTTP_400_BAD_REQUEST,
            ),
        )
    return zev, None, None


def _audit_import_zev_rejection(request, *, action_type, target_type, summary, error_response, metadata, target=None, target_id="", target_display=""):
    """Audit a rejected import/preview ZEV target; 403 maps to DENIED."""
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.IMPORT,
        action_type=action_type,
        target_type=target_type,
        target=target,
        target_id=target_id,
        target_display=target_display,
        summary=summary,
        status=AuditEventStatus.DENIED if error_response.status_code == status.HTTP_403_FORBIDDEN else AuditEventStatus.FAILED,
        metadata=metadata,
    )


def _bucket_trunc(bucket):
    """The ORM truncation for a chart bucket (ADR 0026).

    Day and month buckets are civil days and months, so they truncate in the
    business timezone. Hour buckets truncate in UTC: Zurich's offset is a whole
    number of hours, so the boundaries are the same, and UTC keeps the two
    02:00 hours of the autumn DST change apart instead of merging them.
    """
    if bucket == "hour":
        return partial(TruncHour, tzinfo=dt_timezone.utc)
    trunc_cls = {"month": TruncMonth}.get(bucket, TruncDay)
    return partial(trunc_cls, tzinfo=business_tz())


def _zev_readings(*, match_direction=False, **zev_filter):
    """Readings of the metering points matching ``zev_filter``, named by id: a join
    on ``metering_point__zev_id`` makes the planner read the table once per meter."""
    meters = MeteringPoint.objects.filter(**zev_filter)
    if match_direction:
        # Keep the community chart's single readings query free of joins.
        points = list(meters.values_list("id", "meter_type"))
        return MeterReading.objects.filter(
            Q(direction="in", metering_point_id__in=[pk for pk, kind in points if kind in CONSUMPTION_METER_TYPES])
            | Q(direction="out", metering_point_id__in=[pk for pk, kind in points if kind in PRODUCTION_METER_TYPES])
        )
    return MeterReading.objects.filter(metering_point_id__in=list(meters.values_list("id", flat=True)))


def _civil_day_bin(date_from, date_to):
    """``TruncDay(tzinfo=business_tz())`` for readings from ``date_from`` to ``date_to``
    without a time zone conversion per reading, which dominated long chart ranges
    (PostgreSQL only): each reading is shifted by its day's UTC offset, which on a
    clock-change day switches at local noon, and binned by whole days. The result
    is a UTC datetime whose wall clock is the civil day's midnight.
    """
    def offset(day):
        return datetime(day.year, day.month, day.day, tzinfo=business_tz()).utcoffset()

    days = [date_from + timedelta(days=n) for n in range(max((date_to - date_from).days, 0) + 2)]
    whens = [
        When(timestamp__lt=period_start_dt(day) + timedelta(hours=12), then=Value(offset(day)))
        for day, next_day in zip(days, days[1:]) if offset(day) != offset(next_day)
    ]
    wall_clock = F("timestamp") + Case(*whens, default=Value(offset(days[-1])))
    epoch = datetime(2000, 1, 1, tzinfo=dt_timezone.utc)
    return Func(Value(timedelta(days=1)), wall_clock, Value(epoch), function="DATE_BIN", output_field=DateTimeField())


def _resolve_dashboard_scope(user, zev_id):
    """Return (scope, ZEV ID or IDs, error response).

    Community access takes precedence over participation in the same ZEV.
    A participant-only account falls back to all current memberships if the
    requested ZEV is unknown. A manager or viewer gets a 403 in that case.
    """
    viewable = access.viewable_zev_ids(user)
    manages = user.is_admin or bool(viewable)
    own = access.participant_zev_ids(user)
    if zev_id:
        if access.can_view(user, zev_id):
            return "zev", str(zev_id), None
        if str(zev_id) in {str(pk) for pk in own}:
            return "participant", [zev_id], None
        if manages:
            return None, None, Response({"error": "Permission denied for selected ZEV."}, status=403)
        return "participant", list(own), None
    if manages:
        candidates = Zev.objects.all() if user.is_admin else Zev.objects.filter(pk__in=viewable)
        if candidates.count() == 1:
            return "zev", str(candidates.first().pk), None
        return None, None, Response({"error": "zev_id query parameter is required."}, status=400)
    return "participant", list(own), None


class MeterReadingViewSet(ZevScopedQuerySetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = MeterReadingSerializer
    permission_classes = [IsAuthenticated, HasZevAccess]
    zev_lookup = "metering_point__zev"
    # Not a plain path: a participant sees a reading only inside the window of
    # an assignment they hold (see _participant_q), so this marks the resource
    # as reachable by participants and _participant_q builds the condition.
    participant_path = "metering_point__assignments__participant"
    scope_parent_path = ("metering_point", "zev")

    def _scope_by_relation(self, qs):
        # The civil day of each reading, for matching assignment windows.
        return super()._scope_by_relation(qs.alias(reading_day=TruncDate("timestamp", tzinfo=business_tz())))

    def _participant_q(self, user):
        # Match the holder and both bounds on the same assignment. EXISTS
        # avoids multiplying aggregate sums when a holder returns to a meter.
        reading_day = OuterRef("reading_day")
        assignments = MeteringPointAssignment.objects.filter(
            metering_point_id=OuterRef("metering_point_id"),
            participant__user=user,
            valid_from__lte=reading_day,
        ).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=reading_day))
        assignments = assignments.filter(access.live_participant_q("participant__"))
        return Q(Exists(assignments)) & self._not_disabled_q()

    def get_queryset(self):
        return self.scope_queryset(MeterReading.objects.select_related("metering_point__zev"))

    @extend_schema(responses={
        200: {"type": "array", "items": {"type": "object", "properties": {
            "bucket": {"type": "string", "format": "date-time"},
            "in_kwh": {"type": "number"}, "out_kwh": {"type": "number"},
        }, "required": ["bucket", "in_kwh", "out_kwh"]}},
        422: ApiErrorSerializer,
    })
    @action(detail=False, methods=["get"], url_path="chart-data",
            permission_classes=[IsAuthenticated])
    def chart_data(self, request):
        """
        Return aggregated energy readings (kWh) grouped by time bucket.

        Query params:
          metering_point  – UUID of a single metering point
          zev_id          – UUID of a ZEV (400 if malformed); narrows to
                             its metering points, scoped to the caller like
                             self.get_queryset(). Give it
                             without metering_point to aggregate across
                             every metering point in that ZEV instead of one
                             meter (#650) — the two can also be combined, to
                             narrow one meter's data to a specific ZEV.
          date_from       – YYYY-MM-DD (optional)
          date_to         – YYYY-MM-DD (optional)
          bucket          – day | hour | month  (default: day)
        """
        mp_id = _validated_uuid(request.query_params.get("metering_point"), "metering_point")
        zev_id = _validated_uuid(request.query_params.get("zev_id"), "zev_id")
        if not mp_id and not zev_id:
            return Response({"error": "metering_point or zev_id query parameter is required."}, status=400)

        date_from = parse_optional_date(request.query_params.get("date_from"), "date_from")
        date_to = parse_optional_date(request.query_params.get("date_to"), "date_to")
        bucket = request.query_params.get("bucket", "day")

        trunc_fn = _bucket_trunc(bucket)

        if zev_id and access.can_view(request.user, zev_id):
            # Every reading of a ZEV the caller can view is in scope: name its meters.
            qs = _zev_readings(zev_id=zev_id, match_direction=not mp_id)
        else:
            # get_queryset() -> scope_queryset() already narrows by ?zev_id= (and
            # validates it), so a bare zev_id here — no metering_point — leaves
            # every metering point in that ZEV in qs, which is the aggregate.
            qs = self.get_queryset()
            if not mp_id:
                qs = qs.filter(METER_DIRECTION_Q)
        if mp_id:
            qs = qs.filter(metering_point_id=mp_id)
        # Independent optional bounds: a lone date_from/date_to still filters.
        if date_from:
            qs = qs.filter(timestamp__gte=period_start_dt(date_from))
        if date_to:
            qs = qs.filter(timestamp__lt=period_end_exclusive_dt(date_to))

        # Day and month buckets over a bounded range group by civil day in SQL
        # (months are summed up from their days below) — see _civil_day_bin,
        # which adds two CASE branches a year, so only up to about ten years.
        civil = (bucket != "hour" and date_from and date_to and connection.vendor == "postgresql"
                 and (date_to - date_from).days <= 3660)
        rows = (
            qs.annotate(bucket=_civil_day_bin(date_from, date_to) if civil else trunc_fn("timestamp"))
            .values("bucket")
            .annotate(
                in_kwh=Sum("energy_kwh", filter=Q(direction="in")),
                out_kwh=Sum("energy_kwh", filter=Q(direction="out")),
            )
            .order_by("bucket")
        )

        # A raw sum can combine different sub-hourly intervals. A daily
        # reading, however, gives no information about any single hour.
        if bucket == "hour":
            rows = rows.annotate(
                unknown=Count("id", filter=~Q(resolution__in=ReadingResolution.values)),
                coarse=Count("id", filter=Q(resolution=ReadingResolution.DAILY)),
            )

        pivot: dict = {}
        for row in rows:
            if row.get("unknown"):
                return Response(analysis_error(IncompatibleIntervals()), status=422)
            if row.get("coarse"):
                return Response(analysis_error(InsufficientResolution()), status=422)
            start = row["bucket"]
            if civil:  # The UTC wall clock is the local midnight.
                start = start.replace(tzinfo=business_tz())
                if bucket == "month":
                    start = start.replace(day=1)
            # Exact Decimal sums until the end: a month adds up its days.
            totals = pivot.setdefault(start.isoformat(), [0, 0])
            totals[0] += row["in_kwh"] or 0
            totals[1] += row["out_kwh"] or 0
        return Response([
            {"bucket": key, "in_kwh": float(in_kwh), "out_kwh": float(out_kwh)}
            for key, (in_kwh, out_kwh) in pivot.items()
        ])

    @action(detail=False, methods=["get"], url_path="raw-data", permission_classes=[IsAuthenticated])
    def raw_data(self, request):
        """
        Raw metering readings for one metering point, in one of two modes:

          - summary (default): one aggregated row per Swiss civil day
            ({date, in_kwh, out_kwh, readings_count}), for a compact overview
            table. The individual readings are deliberately omitted so the
            payload stays small even over long periods.
          - detail (``date=YYYY-MM-DD``): the individual readings for that single
            day, fetched lazily when a day row is expanded.

        Both modes use Europe/Zurich day boundaries; stored timestamps are UTC.
        """
        mp_id = _validated_uuid(request.query_params.get("metering_point"), "metering_point")
        if not mp_id:
            return Response({"error": "metering_point query parameter is required."}, status=400)

        qs = self.get_queryset().filter(metering_point_id=mp_id)

        # ── Detail mode: one day's individual readings ─────────────────────────
        detail_date = parse_optional_date(request.query_params.get("date"), "date")
        if detail_date:
            day = detail_date
            day_start, day_end = period_window(day, day)
            readings = qs.filter(
                timestamp__gte=day_start, timestamp__lt=day_end
            ).order_by("timestamp")
            return Response([
                {
                    "timestamp": reading.timestamp.isoformat(),
                    "direction": reading.direction,
                    "energy_kwh": float(reading.energy_kwh),
                    "resolution": reading.resolution,
                    "import_source": reading.import_source,
                    "condition": reading.condition,
                }
                for reading in readings
            ])

        # ── Summary mode: one aggregated row per civil day ─────────────────────
        date_from = parse_optional_date(request.query_params.get("date_from"), "date_from")
        date_to = parse_optional_date(request.query_params.get("date_to"), "date_to")
        if date_from:
            qs = qs.filter(timestamp__gte=period_start_dt(date_from))
        if date_to:
            qs = qs.filter(timestamp__lt=period_end_exclusive_dt(date_to))

        rows = (
            qs.annotate(day=TruncDay("timestamp", tzinfo=business_tz()))
            .values("day", "direction")
            .annotate(total_kwh=Sum("energy_kwh"), reading_count=Count("id"))
            .order_by("day")
        )

        day_map: dict = {}
        for row in rows:
            key = row["day"].date().isoformat()
            day = day_map.setdefault(
                key, {"date": key, "in_kwh": 0.0, "out_kwh": 0.0, "readings_count": 0}
            )
            day["readings_count"] += row["reading_count"]
            if row["direction"] == "in":
                day["in_kwh"] = float(row["total_kwh"])
            elif row["direction"] == "out":
                day["out_kwh"] = float(row["total_kwh"])

        return Response(sorted(day_map.values(), key=lambda row: row["date"]))

    @extend_schema(
        parameters=[ReadingsCsvParams],
        responses={(200, "text/csv"): OpenApiTypes.BINARY, (400, "application/json"): OpenApiTypes.OBJECT},
    )
    @action(
        detail=False, methods=["get"], url_path="raw-data-csv", permission_classes=[IsAuthenticated],
        content_negotiation_class=ReadingsCsvNegotiation,
    )
    def raw_data_csv(self, request):
        """Download one meter's readings for up to 3,660 Swiss calendar days, both dates inclusive."""
        return readings_csv_response(self.get_queryset(), request.query_params)

    @extend_schema(parameters=[SavingsRange], responses=SavingsOptionsSerializer)
    @action(detail=False, methods=["get"], url_path="savings-options", permission_classes=[IsAuthenticated])
    def savings_options(self, request):
        """Reference prices and the caller's selectable participations with consumption meter labels."""
        params = SavingsRange(data=request.query_params)
        params.is_valid(raise_exception=True)
        return Response(savings_options(request.user, **params.validated_data))

    @extend_schema(parameters=[SavingsParams], responses=SavingsEstimateSerializer)
    @action(detail=False, methods=["get"], url_path="managed-savings", permission_classes=[IsAuthenticated])
    def managed_savings(self, request):
        """Compare official purchases without consulting personal energy data."""
        return self._estimate(request, managed=True)

    @extend_schema(parameters=[SavingsParams], responses=SavingsEstimateSerializer)
    @action(detail=False, methods=["get"], url_path="savings", permission_classes=[IsAuthenticated])
    def savings(self, request):
        """Estimate energy purchases for one current participation."""
        return self._estimate(request, managed=False)

    def _estimate(self, request, *, managed):
        params = SavingsParams(data=request.query_params)
        params.is_valid(raise_exception=True)
        result = simulate_savings(request.user, managed=managed, **params.validated_data)
        return Response(result)

    @extend_schema(responses={200: OpenApiTypes.OBJECT, 422: ApiErrorSerializer})
    @action(detail=False, methods=["get"], url_path="dashboard-summary", permission_classes=[IsAuthenticated])
    def dashboard_summary(self, request):
        """Summarise metering for a community or the caller’s own participations."""
        user = request.user
        date_from = parse_optional_date(request.query_params.get("date_from"), "date_from")
        date_to = parse_optional_date(request.query_params.get("date_to"), "date_to")
        bucket = request.query_params.get("bucket", "day")
        zev_id = _validated_uuid(request.query_params.get("zev_id"), "zev_id")
        selected_participant_id = _validated_uuid(request.query_params.get("participant_id"), "participant_id")
        trunc_fn = _bucket_trunc(bucket)

        kind, scope, error = _resolve_dashboard_scope(user, zev_id)
        if error is not None:
            return error
        if kind == "zev":
            selected_zev_id = scope
            qs = _zev_readings(zev_id=selected_zev_id)
            if date_from:
                qs = qs.filter(timestamp__gte=period_start_dt(date_from))
            if date_to:
                qs = qs.filter(timestamp__lt=period_end_exclusive_dt(date_to))
            if selected_participant_id and selected_zev_id and not Participant.objects.filter(
                id=selected_participant_id,
                zev_id=selected_zev_id,
            ).exists():
                return Response({"error": "Participant not found for selected ZEV."}, status=404)

            try:
                result = owner_dashboard_summary(qs, trunc_fn, selected_participant_id)
            except AllocationError as exc:
                return Response(analysis_error(exc), status=422)
            result["bucket"] = bucket
            attach_owner_gross(
                result, window_for(date_from, date_to), bucket, selected_participant_id,
                user=user, zev_id=selected_zev_id,
            )
            return Response(result)

        # participant path
        # Membership scopes the analytics pool. Personal totals are resolved
        # from its assignment windows and community weights, so they include
        # shares of meters held by other participants (or no personal meter).
        zev_ids = Zev.objects.filter(pk__in=scope, disabled_at__isnull=True).values_list("id", flat=True)
        zev_qs = _zev_readings(zev_id__in=zev_ids)
        if date_from:
            zev_qs = zev_qs.filter(timestamp__gte=period_start_dt(date_from))
        if date_to:
            zev_qs = zev_qs.filter(timestamp__lt=period_end_exclusive_dt(date_to))

        try:
            result = participant_dashboard_summary(zev_qs, trunc_fn, user, zev_ids)
        except AllocationError as exc:
            return Response(analysis_error(exc), status=422)
        result["bucket"] = bucket
        own_participant_ids = Participant.objects.filter(
            access.live_participant_q(), user=user, zev_id__in=zev_ids
        ).values_list("id", flat=True)
        attach_participant_gross(result, own_participant_ids, window_for(date_from, date_to), bucket)
        return Response(result)

    @extend_schema(responses={200: OpenApiTypes.OBJECT, 422: ApiErrorSerializer})
    @action(detail=False, methods=["get"], url_path="hourly-profile", permission_classes=[IsAuthenticated])
    def hourly_profile(self, request):
        """
        Return a 24-hour average daily consumption profile for a participant,
        split into local ZEV energy and grid import.

        Query params:
          date_from      – YYYY-MM-DD (required)
          date_to        – YYYY-MM-DD (required)
          zev_id         – UUID, required for community access unless exactly one ZEV is visible
          participant_id – UUID, required for a profile in community view and ignored in participant view
        """
        user = request.user
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if not date_from or not date_to:
            return Response({"error": "date_from and date_to are required."}, status=400)

        ps = parse_optional_date(date_from, "date_from")
        pe = parse_optional_date(date_to, "date_to")
        start_dt, end_dt = period_window(ps, pe)

        zev_id = _validated_uuid(request.query_params.get("zev_id"), "zev_id")
        participant_id = _validated_uuid(request.query_params.get("participant_id"), "participant_id")

        kind, scope, error = _resolve_dashboard_scope(user, zev_id)
        if error is not None:
            return error
        if kind == "participant":
            zev_ids = list(
                Zev.objects.filter(pk__in=scope, disabled_at__isnull=True)
                .order_by("id").values_list("id", flat=True)
            )
            if not zev_ids:
                return Response({"hourly_profile": None})
            participant_ids = list(
                Participant.objects.filter(access.live_participant_q(), user=user, zev_id__in=zev_ids)
                .values_list("id", flat=True)
            )
            selected_zev_id = zev_ids[0]
        else:
            selected_zev_id = scope
            if participant_id:
                if not Participant.objects.filter(id=participant_id, zev_id=selected_zev_id).exists():
                    return Response({"error": "Participant not found for selected ZEV."}, status=404)
                participant_ids = [participant_id]
            else:
                return Response({"hourly_profile": None})

        try:
            result = compute_hourly_profile(selected_zev_id, participant_ids, start_dt, end_dt, ps, pe)
        except AllocationError as exc:
            return Response(analysis_error(exc), status=422)
        return Response(attach_hourly_gross(result, participant_ids, ps, pe))

    @action(detail=False, methods=["get"], url_path="data-quality-status", permission_classes=[IsAuthenticated])
    def data_quality_status(self, request):
        """
        Detect missing daily readings per metering point over a date range.

        Query params:
          date_from       – YYYY-MM-DD (default: 30 days ago)
          date_to         – YYYY-MM-DD (default: yesterday, never before date_from)
          zev_id          – UUID (optional, for filtering)
          metering_point  – UUID (optional, narrows to a single meter)

        Returns array of metering points with gaps and data completeness.
        """
        today = date_type.today()
        date_from = parse_optional_date(request.query_params.get("date_from"), "date_from") or today - timedelta(days=30)
        # Today's readings arrive with the next import, so the default window
        # ends yesterday rather than flagging every meter with a one-day gap.
        date_to = parse_optional_date(request.query_params.get("date_to"), "date_to") or max(today - timedelta(days=1), date_from)

        # Scoped from ``MeteringPoint`` directly (mirroring
        # ``MeteringPointViewSet``'s own role scoping) rather than from
        # existing ``MeterReading`` rows, so a meter that has never received
        # a single reading — the worst data-quality state there is — still
        # gets a 0%-complete row instead of being silently omitted (#634).
        user = request.user
        if user.is_admin:
            metering_points = MeteringPoint.objects.all()
        else:
            metering_points = MeteringPoint.objects.filter(
                Q(zev_id__in=access.viewable_zev_ids(user))
                | (Q(assignments__participant__user=user, zev__disabled_at__isnull=True)
                   & access.live_participant_q("assignments__participant__"))
            ).distinct()

        zev_id = _validated_uuid(request.query_params.get("zev_id"), "zev_id")
        if zev_id:
            metering_points = metering_points.filter(zev_id=zev_id)

        metering_point_id = _validated_uuid(request.query_params.get("metering_point"), "metering_point")
        if metering_point_id:
            metering_points = metering_points.filter(id=metering_point_id)

        result = compute_data_quality_status(metering_points, date_from, date_to)
        return Response({
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "metering_points": result,
        })


class HeldReadingsPagination(PageNumberPagination):
    def get_paginated_response(self, data):
        response = super().get_paginated_response(data)
        response.data["page_size"] = self.get_page_size(self.request)
        return response

    def get_paginated_response_schema(self, schema):
        response = super().get_paginated_response_schema(schema)
        response["properties"]["page_size"] = {"type": "integer", "minimum": 1}
        response["required"].append("page_size")
        return response


class QuarantinedReadingViewSet(ZevScopedQuerySetMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only current held observations; participant links do not grant access."""

    serializer_class = QuarantinedReadingSerializer
    permission_classes = [IsAuthenticated, HasZevAccess]
    pagination_class = HeldReadingsPagination
    zev_lookup = "metering_point__zev"
    participant_path = None

    def get_queryset(self):
        accepted = MeterReading.objects.filter(
            metering_point_id=OuterRef("metering_point_id"),
            timestamp=OuterRef("timestamp"),
            direction=OuterRef("direction"),
        )
        qs = QuarantinedReading.objects.select_related("metering_point__zev").annotate(
            accepted_energy_kwh=Subquery(accepted.values("energy_kwh")[:1]),
        )
        qs = self.scope_queryset(qs)

        metering_point = _validated_uuid(
            self.request.query_params.get("metering_point"), "metering_point"
        )
        if metering_point:
            qs = qs.filter(metering_point_id=metering_point)

        import_batch = _validated_uuid(
            self.request.query_params.get("import_batch"), "import_batch"
        )
        if import_batch:
            qs = qs.filter(import_batch=import_batch)

        date_from = parse_optional_date(self.request.query_params.get("date_from"), "date_from")
        date_to = parse_optional_date(self.request.query_params.get("date_to"), "date_to")
        if date_from:
            qs = qs.filter(timestamp__gte=period_start_dt(date_from))
        if date_to:
            qs = qs.filter(timestamp__lt=period_end_exclusive_dt(date_to))

        return qs.order_by("metering_point_id", "timestamp", "direction", "id")


class ImportSelectionChanged(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = {
        "code": "import_selection_changed",
        "detail": "The selected imports changed. Nothing was deleted. Refresh the history and review again.",
    }


class ImportLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = ImportLogSerializer
    permission_classes = [IsAuthenticated, HasZevAccess]

    def get_serializer_class(self):
        return ImportLogListSerializer if getattr(self, "action", None) == "list" else ImportLogSerializer

    def get_queryset(self):
        user = self.request.user
        base = ImportLog.objects.select_related("zev", "imported_by")
        if getattr(self, "action", None) == "list":
            base = base.defer("reading_changes", "csv_decision")
        if user.is_admin:
            return base.all()
        if self.request.method in SAFE_METHODS:
            return base.filter(Q(zev_id__in=access.viewable_zev_ids(user)) | Q(imported_by=user)).distinct()
        # Deleting a log takes a manager of its ZEV (or the importer of a log
        # that belongs to no ZEV).
        return base.filter(
            Q(zev_id__in=access.managed_zev_ids(user)) | Q(imported_by=user, zev__isnull=True)
        ).distinct()

    def _delete_import_logs(self, filters, *, reviewed=None):
        """Delete the selected logs and their billable and held readings.

        Returns ``(result, by_zev)``: ``result`` is the response payload and
        ``by_zev`` maps each affected ``Zev`` (``None`` for logs without one)
        to its own counts, so the audit trail can be scoped per community.
        A log that replaced prior billable or held values protects the whole
        selection: the check runs before any delete, so a bulk request
        containing one protected import changes nothing.
        """
        with transaction.atomic():
            # Freeze the visible selection, then lock parents before logs as restore does.
            queryset = self.get_queryset().filter(**filters)
            selected = list(queryset.select_related(None).only("batch_id", "zev", "imported_by"))
            if reviewed is not None and {log.pk: log.batch_id for log in selected} != reviewed:
                raise ImportSelectionChanged
            _, affected_zev_ids = deletion_scope(selected)
            user = self.request.user

            def authorize(logs):
                if user.is_admin:
                    return
                if affected_zev_ids - access.managed_zev_ids(user):
                    raise PermissionDenied("You do not have access to all ZEVs affected by this deletion.")
                if any(log.zev_id is None and log.imported_by_id != user.pk for log in logs):
                    raise PermissionDenied("You do not have access to all selected imports.")

            authorize(selected)
            ordered_zev_ids = sorted(affected_zev_ids)
            for zev_id in ordered_zev_ids:
                lock_zev_key_share(zev_id)
            logs = list(
                ImportLog.objects.filter(pk__in=[log.pk for log in selected])
                .only("batch_id", "zev", "imported_by", "rows_overwritten", "result_counts")
                .order_by("pk").select_for_update()
            )
            if reviewed is not None and {log.pk: log.batch_id for log in logs} != reviewed:
                raise ImportSelectionChanged
            codes = {protection_code(log) for log in logs}
            if OVERWRITE_PROTECTED in codes:
                raise ValidationError({
                    "code": OVERWRITE_PROTECTED,
                    "error": "Imports that overwrote readings cannot be deleted. No imports were deleted.",
                })
            if QUARANTINE_REPLACE_PROTECTED in codes:
                raise ValidationError({
                    "code": QUARANTINE_REPLACE_PROTECTED,
                    "error": "Imports that replaced held readings cannot be deleted. No imports were deleted.",
                })
            batch_ids, current_scopes = deletion_scope(logs)
            if current_scopes - affected_zev_ids:
                raise ValidationError("Import scope changed while waiting; retry the deletion.")
            for zev_id in ordered_zev_ids:
                lock_billing_inputs(zev_id)
            access.refresh_write_access(user)
            self.check_permissions(self.request)
            authorize(logs)
            zevs = Zev.objects.in_bulk(ordered_zev_ids)
            for zev in zevs.values():
                assert_zev_not_disabled(user, zev)
            if reviewed is not None:
                # Imports or grants may have changed during a lock wait.
                current = self.get_queryset().filter(**filters).order_by().values_list("pk", "batch_id")
                if dict(current) != reviewed:
                    raise ImportSelectionChanged
            by_zev = {}

            def counts_for(zev):
                return by_zev.setdefault(zev, {
                    "deleted_logs": 0, "deleted_readings": 0,
                    "deleted_quarantined_readings": 0, "deleted_slots": [],
                    "deleted_slots_truncated": False,
                })

            for log in logs:
                counts_for(zevs.get(log.zev_id))["deleted_logs"] += 1
            from invoices.reading_impact import flag_deleted_slot_impacts

            for zev in zevs.values():
                counts = counts_for(zev)
                readings = MeterReading.objects.filter(import_batch__in=batch_ids, metering_point__zev=zev)
                held = QuarantinedReading.objects.filter(import_batch__in=batch_ids, metering_point__zev=zev)
                counts["deleted_slots"], counts["deleted_slots_truncated"] = collect_deleted_slots(
                    batch_ids, zev_id=zev.pk,
                )
                reading_batches = list(readings.order_by().values_list("import_batch", flat=True).distinct())
                flag_deleted_slot_impacts(zev=zev, readings=readings, batch_ids=reading_batches)
                counts["deleted_readings"], _ = readings.delete()
                counts["deleted_quarantined_readings"], _ = held.delete()
            slots_truncated = any(counts["deleted_slots_truncated"] for counts in by_zev.values())
            ImportLog.objects.filter(pk__in=[log.pk for log in logs]).delete()

        result = {
            "deleted_logs": len(logs),
            "deleted_readings": sum(counts["deleted_readings"] for counts in by_zev.values()),
            "deleted_quarantined_readings": sum(counts["deleted_quarantined_readings"] for counts in by_zev.values()),
            "deleted_slots_truncated": slots_truncated,
        }
        return result, by_zev

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        result, by_zev = self._delete_import_logs({"pk": instance.pk})
        for zev, counts in by_zev.items():
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.METERING,
                action_type="import_log.delete",
                target_type="metering.ImportLog",
                target_id=str(instance.pk), target_display=str(instance.batch_id),
                zev=zev,
                summary=f"Deleted import log {instance.pk} and related readings.",
                metadata=counts,
            )
        return Response(result, status=status.HTTP_200_OK)

    @extend_schema(request=BulkDeleteImportsSerializer, responses={
        200: OpenApiTypes.OBJECT,
        400: OpenApiResponse(OpenApiTypes.OBJECT, description="Invalid review or filters, disabled ZEV or protected import."),
        409: ApiErrorSerializer,
    })
    @action(detail=False, methods=["post"], url_path="bulk-delete")
    @transaction.atomic
    def bulk_delete(self, request):
        """Delete exactly the reviewed imports and their readings.

        Use reviewed_all or reviewed_period. Period bounds are inclusive Swiss civil days.
        Never fall back to a legacy mode if a server rejects the request.
        """
        serializer = BulkDeleteImportsSerializer(data=request.data)
        if not serializer.is_valid():
            if not isinstance(request.data, dict) or "reviewed_imports" in serializer.errors:
                return Response({
                    "code": "import_review_required",
                    "detail": "Provide the reviewed import IDs and batch IDs. Refresh the history and review again.",
                }, status=status.HTTP_400_BAD_REQUEST)
            if "mode" in serializer.errors:
                return Response({"error": "Unsupported deletion mode."}, status=status.HTTP_400_BAD_REQUEST)
            raise ValidationError(serializer.errors)
        data = serializer.validated_data
        mode = data["mode"].removeprefix("reviewed_")
        filters = {}
        zev_id = data.get("zev_id")
        if zev_id:
            filters["zev_id"] = zev_id

        if mode == "period":
            date_from = data.get("date_from")
            date_to = data.get("date_to")
            if not date_from or not date_to:
                return Response({"error": "date_from and date_to are required for period deletion."}, status=status.HTTP_400_BAD_REQUEST)
            if date_to < date_from:
                return Response({"error": "date_to must be on or after date_from."}, status=status.HTTP_400_BAD_REQUEST)
            # Civil days, matching the frontend visible-count computation.
            try:
                start, end = period_window(date_from, date_to)
            except OverflowError:
                return Response({"error": "The period is outside the supported date range."}, status=status.HTTP_400_BAD_REQUEST)
            filters.update(created_at__gte=start, created_at__lt=end)

        result, by_zev = self._delete_import_logs(filters, reviewed=data["reviewed_imports"])
        result["mode"] = mode
        result["timezone"] = str(business_tz())
        request_metadata = {
            "mode": mode,
            "zev_id": str(zev_id) if zev_id else None,
            "date_from": date_from.isoformat() if mode == "period" else "",
            "date_to": date_to.isoformat() if mode == "period" else "",
            "timezone": str(business_tz()),
        }
        # Audit each affected ZEV separately. Logs belong to their original ZEV,
        # readings and samples to their current one. No-op deletes stay unscoped.
        for zev, counts in (by_zev or {None: {"deleted_logs": 0, "deleted_readings": 0}}).items():
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.METERING,
                action_type="import_log.bulk_delete",
                target_type="metering.ImportLog",
                zev=zev,
                summary="Bulk deleted import logs and related readings.",
                metadata={**request_metadata, **counts},
            )
        return Response(result, status=status.HTTP_200_OK)


def _csv_options(data):
    """Preview and upload must agree on every interpretation setting."""
    return {
        "column_map": {k[4:]: v for k, v in data.items() if k.startswith("col_")},
        "has_header": data.get("has_header", "true"), "delimiter": data.get("delimiter", ","),
        "format_profile": data.get("format_profile", "standard"),
        "timestamp_format": data.get("timestamp_format") or None,
        "interval_minutes": data.get("interval_minutes"),
        "standard_interval_minutes": data.get("standard_interval_minutes"),
        "values_count": data.get("values_count", 96),
        "overwrite_existing": data.get("overwrite_existing", False),
        "timestamp_timezone": data.get("timestamp_timezone") or None,
        "timestamp_position": data.get("timestamp_position"),
        "source_unit": data.get("source_unit"), "series_units": data.get("series_units"),
    }


def _unit_audit(series):
    return {"series_count": len(series), "source_units": sorted({s["unit"] for s in series if s["unit"]})}


class ImportView(viewsets.ViewSet):
    """Handles CSV and SDAT-CH file uploads for metering data."""
    permission_classes = [IsAuthenticated, HasZevAccess]
    parser_classes = [MultiPartParser, FormParser]
    # ImportThrottle bounds bulk uploads per user; ApiKeyRateThrottle stays so
    # view-level lists (which replace DEFAULT_THROTTLE_CLASSES) keep counting
    # key-authenticated requests against the key budget.
    throttle_classes = [ApiKeyRateThrottle, ImportThrottle]

    @action(detail=False, methods=["post"], url_path="csv")
    def upload_csv(self, request):
        return self._do_import(request, source="csv")

    @action(detail=False, methods=["post"], url_path="sdatch")
    def upload_sdatch(self, request):
        return self._do_import(request, source="sdatch")

    @action(detail=False, methods=["post"], url_path="detect-csv")
    def detect_csv_import(self, request):
        """Suggest wizard settings from the file's content (advisory, no DB access)."""
        file = request.FILES.get("file")
        if not file:
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            return Response(detect_csv_settings(file))
        except ImportFileError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=["post"], url_path="preview-csv")
    def preview_csv_import(self, request):
        file = request.FILES.get("file")
        if not file:
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.IMPORT,
                action_type="import.preview_csv",
                target_type="metering.ImportLog",
                summary="CSV import preview failed: no file provided.",
                status=AuditEventStatus.FAILED,
            )
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)

        zev, _, error_response = _resolve_import_target_zev(request, for_write=False)
        if error_response is not None:
            raw_zev_id = str(request.data.get("zev_id") or "")
            _audit_import_zev_rejection(
                request,
                action_type="import.preview_csv",
                target_type="zev.Zev",
                summary=f"CSV import preview rejected: {error_response.data.get('error', 'validation failed')}.",
                error_response=error_response,
                metadata={"filename": file.name, "error": error_response.data.get("error")},
                target=zev,
                target_id=str(zev.id) if zev is not None else raw_zev_id,
                target_display=zev.name if zev is not None else raw_zev_id,
            )
            return error_response

        options = _csv_options(request.data)
        format_profile = options["format_profile"]
        try:
            payload = preview_csv(file, request.user, zev=zev, **options)
        except ImportFileError as exc:
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.IMPORT,
                action_type="import.preview_csv",
                target_type="metering.ImportLog",
                summary="CSV import preview failed: file could not be read.",
                status=AuditEventStatus.FAILED,
                metadata={"error": str(exc), "filename": file.name},
            )
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.IMPORT,
                action_type="import.preview_csv",
                target_type="metering.ImportLog",
                summary="CSV import preview failed.",
                status=AuditEventStatus.FAILED,
                metadata={"error": str(exc), "filename": file.name},
            )
            raise

        record_audit_event(
            request=request,
            action_category=AuditActionCategory.IMPORT,
            action_type="import.preview_csv",
            target_type="metering.ImportLog",
            summary="Generated CSV import preview.",
            metadata={
                "filename": file.name,
                "zev_id": str(zev.id),
                "format_profile": format_profile if format_profile in FORMAT_PROFILES else "invalid",
                "interval_minutes": payload["interval_minutes"],
                "values_count": int(options["values_count"]),
                **_unit_audit(payload.get("series", [])),
                "timestamp_timezone": payload["timestamp_timezone"],
                "timestamp_position": payload["timestamp_position"],
            },
        )
        return Response(payload)

    def _do_import(self, request, source):
        file = request.FILES.get("file")
        if not file:
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.IMPORT,
                action_type="import.upload",
                target_type="metering.ImportLog",
                summary=f"{source.upper()} import failed: no file provided.",
                status=AuditEventStatus.FAILED,
                metadata={"source": source},
            )
            return Response({"error": "No file provided."}, status=status.HTTP_400_BAD_REQUEST)

        if source == "csv":
            zev, _, error_response = _resolve_import_target_zev(request, for_write=True)
            if error_response is not None:
                raw_zev_id = str(request.data.get("zev_id") or "")
                _audit_import_zev_rejection(
                    request,
                    action_type="import.upload",
                    target_type="zev.Zev",
                    summary=f"CSV import rejected: {error_response.data.get('error', 'validation failed')}.",
                    error_response=error_response,
                    metadata={"source": source, "filename": file.name, "error": error_response.data.get("error")},
                    target=zev,
                    target_id=str(zev.id) if zev is not None else raw_zev_id,
                    target_display=zev.name if zev is not None else raw_zev_id,
                )
                return error_response
            try:
                result = import_csv(
                    file, request.user, zev=zev, confirmation=request.data.get("confirmation"), **_csv_options(request.data),
                )
                log = result.log
                if result.replayed:
                    return Response(ImportLogSerializer(log).data)
            except PreviewChanged:
                record_audit_event(
                    request=request, action_category=AuditActionCategory.IMPORT, action_type="import.upload",
                    target_type="zev.Zev", target=zev, target_id=str(zev.pk), target_display=zev.name,
                    summary="CSV import requires a new preview.", status=AuditEventStatus.FAILED,
                    metadata={"filename": file.name, "source": source, "code": "unit_confirmation"},
                )
                return Response(
                    {"code": "unit_confirmation", "detail": CSV_UNIT_ERRORS["unit_confirmation"]},
                    status=status.HTTP_409_CONFLICT if request.data.get("confirmation") else status.HTTP_400_BAD_REQUEST,
                )
            except ImportFileError as exc:
                record_audit_event(
                    request=request,
                    action_category=AuditActionCategory.IMPORT,
                    action_type="import.upload",
                    target_type="metering.ImportLog",
                    summary="CSV import failed: file could not be read.",
                    status=AuditEventStatus.FAILED,
                    metadata={"error": str(exc), "filename": file.name, "source": source},
                )
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            zev, zev_reason, error_response = _resolve_import_target_zev(request, for_write=True)
            if error_response is not None:
                summary = {
                    "missing": "SDAT-CH import failed: ZEV not selected.",
                    "invalid": "SDAT-CH import failed: invalid ZEV id.",
                    "not_found": "SDAT-CH import failed: ZEV not found.",
                    "forbidden": "Denied SDAT-CH import due to tenant scope.",
                    "disabled": "SDAT-CH import failed: ZEV is disabled.",
                }[zev_reason]
                _audit_import_zev_rejection(
                    request,
                    action_type="import.upload",
                    target_type="zev.Zev",
                    summary=summary,
                    error_response=error_response,
                    metadata={"source": source, "filename": file.name, "error": error_response.data.get("error")},
                    target=zev,
                    target_id=str(zev.id) if zev is not None else str(request.data.get("zev_id") or ""),
                    target_display=zev.name if zev is not None else str(request.data.get("zev_id") or ""),
                )
                return error_response
            log = import_sdatch(file, zev, request.user)

        metadata = {
            "source": source,
            "filename": log.filename,
            "rows_total": log.rows_total,
            "rows_imported": log.rows_imported,
            "rows_skipped": log.rows_skipped,
            "timestamp_timezone": log.timestamp_timezone,
            "timestamp_position": log.timestamp_position,
        }
        if source == "csv":
            metadata.update(_unit_audit(log.csv_decision.get("series", [])))
            metadata["interval_minutes"] = log.csv_decision.get("interval_minutes")
        if source == "sdatch":
            metadata.update(
                {
                    "result_status": log.result_status,
                    "result_counts": log.result_counts,
                    "rows_overwritten": log.rows_overwritten,
                    "issues": len(log.issues or []),
                }
            )
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.IMPORT,
            action_type="import.upload",
            target_type="metering.ImportLog",
            target=log,
            target_id=str(log.id),
            target_display=str(log.batch_id),
            summary="Rejected CSV import." if log.csv_decision.get("rejected") else f"Completed {source.upper()} import for {log.rows_imported} rows.",
            status=AuditEventStatus.FAILED if log.csv_decision.get("rejected") else AuditEventStatus.SUCCESS,
            metadata=metadata,
        )

        notification_producers.notify_metering_data(log)
        notification_producers.notify_import_outcome(log)

        return Response(ImportLogSerializer(log).data, status=status.HTTP_201_CREATED)
