"""Endpoints for supplementary energy data sources (SPEC §5).

Everything answers ``404`` while the feature flag is off. Reads are scoped like the
rest of the ZEV (``ZevScopedQuerySetMixin``): a participant sees only their own
sources, a manager or viewer those of their ZEVs. Writes are decided per action in
``permissions``; the mixin's manager-only write scoping is bypassed on purpose,
because the owner of a source is a participant.
"""

from __future__ import annotations

import csv
import io
from contextlib import nullcontext

from django.core.cache import cache
from django.db import transaction
from django.http import Http404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, OpenApiTypes, extend_schema, inline_serializer

from allocation.read_model import PRODUCTION_METER_TYPES
from allocation.validity import active_on, period_end_exclusive_dt, period_start_dt
from audit.models import AuditActionCategory
from audit.services import build_diff, build_instance_snapshot, record_audit_event
from config.query_params import parse_optional_date, parse_optional_uuid
from django.utils import timezone
from zev import access
from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, Zev
from zev.scoping import ZevScopedQuerySetMixin, assert_zev_not_disabled

from accounts.authentication import lock_credential_issuer
from accounts.permissions import NotWhileImpersonating

from ..live import store as live_store
from ..live.permissions import readable_zev
from ..models import SourceTarget, SupplementaryProvider, SupplementarySource, SupplementaryStatus
from ..tasks import (
    queue_forecast_refresh, queue_sync, refresh_forecast_source, refresh_forecast_source_impl, source_audit_metadata,
    sync_supplementary_source,
)
from . import ingest as ingest_service
from . import reconcile as reconcile_service
from . import sync as sync_service
from .authentication import IsPushSource, SupplementaryPushAuthentication, SupplementaryPushThrottle
from . import own_series, permissions
from .permissions import SupplementarySourcePermission, require_feature
from .providers import PROVIDERS, ProviderAuthError, ProviderError
from .serializers import (
    CsvUploadSerializer,
    InactiveSourceMeter,
    IngestResultSerializer,
    IngestSerializer,
    PurgeSerializer,
    SupplementarySourceCreatedSerializer,
    SupplementarySourceErrorSerializer,
    SupplementarySourceSerializer,
)

AUDIT_TARGET = "metering.SupplementarySource"
TRACKED_FIELDS = ["label", "enabled", "external_id"]
HISTORY_REFUSED = "This source does not provide history."
CSV_MAX_BYTES = 8 * 1024 * 1024
SYNC_COOLDOWN_S = 5 * 60


class FeatureGatedMixin:
    def initial(self, request, *args, **kwargs):
        require_feature()
        super().initial(request, *args, **kwargs)


def _audit(request, action_type, source, summary, *, metadata=None, changes=None):
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.METERING,
        action_type=f"supplementary_source.{action_type}",
        target_type=AUDIT_TARGET,
        target=source,
        target_id=str(source.pk),
        target_display=source.display_name,
        summary=summary,
        metadata={**source_audit_metadata(source), **(metadata or {})},
        changes=changes,
    )


class SupplementarySourceViewSet(
    FeatureGatedMixin,
    ZevScopedQuerySetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = SupplementarySourceSerializer
    permission_classes = [IsAuthenticated, NotWhileImpersonating, SupplementarySourcePermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    # Source creation and push-token rotation are unavailable during impersonation.
    impersonation_exempt_actions = frozenset(
        {"partial_update", "destroy", "disconnect", "purge", "test", "sync",
         "import_csv", "revoke_push_token"}
    )

    zev_lookup = "zev"
    participant_path = "participant"
    # The owner is a participant, so writes are scoped like reads and decided per action
    # in SupplementarySourcePermission instead of by the mixin's manager-only write scope.
    viewer_allowed_actions = frozenset(
        {"create", "partial_update", "destroy", "disconnect", "purge", "test", "sync",
         "rotate_push_token", "revoke_push_token", "import_csv"}
    )
    scope_parent_path = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SupplementarySource.objects.none()
        qs = self.scope_queryset(
            SupplementarySource.objects.select_related("metering_point", "zev", "participant")
        )
        metering_point = parse_optional_uuid(self.request.query_params.get("metering_point"), "metering_point")
        if metering_point is not None:
            qs = qs.filter(metering_point_id=metering_point)
        return qs

    def _refuse_if_zev_disabled(self, source):
        self.assert_target_not_disabled(source)

    def _locked_connection(self):
        # Anonymisation disconnects the source under this row lock. Read the
        # holder separately after any wait, not from a pre-lock joined snapshot.
        rows = self.filter_queryset(self.get_queryset()).select_related(None).select_for_update(of=("self",))
        source = get_object_or_404(rows, pk=self.kwargs["pk"])
        self.check_object_permissions(self.request, source)
        self._refuse_if_zev_disabled(source)
        if source.participant_id and source.participant.anonymized_at:
            raise ValidationError({"detail": "This source belongs to an archived membership and can no longer be changed."})
        return source

    # ---- create / update / delete ----

    @extend_schema(responses={201: SupplementarySourceCreatedSerializer, 400: SupplementarySourceErrorSerializer})
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assert_zev_not_disabled(request.user, serializer.validated_data["zev"])
        with transaction.atomic():
            source = serializer.save()
            _audit(
                request, "create", source,
                f"Connected a {source.get_provider_display()} energy data source to {source.display_name}.",
                metadata={
                    "zev_id": str(source.zev_id),
                    "provider": source.provider,
                    "participant_id": str(source.participant_id) if source.participant_id else None,
                    "created_by_admin": request.user.is_admin and (
                        source.participant_id is None or source.participant.user_id != request.user.pk
                    ),
                },
            )
        queue_sync(source, backfill=True)
        queue_forecast_refresh(source)
        data = self.get_serializer(source).data
        push_token = getattr(serializer, "push_token", None)
        body = {**data, **({"push_token": push_token} if push_token else {})}
        return Response(body, status=status.HTTP_201_CREATED)

    @extend_schema(responses={200: SupplementarySourceSerializer, 400: SupplementarySourceErrorSerializer})
    def partial_update(self, request, *args, **kwargs):
        with transaction.atomic():
            source = self._locked_connection()
            serializer = self.get_serializer(source, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            before = build_instance_snapshot(source, TRACKED_FIELDS)
            was_enabled = source.enabled
            had_history = source.provides_history
            had_forecast = source.provides_forecast
            source = serializer.save()
            changes = build_diff(before, build_instance_snapshot(source, TRACKED_FIELDS), TRACKED_FIELDS)
            _audit(
                request, "update", source, f"Updated energy data source for {source.display_name}.",
                changes=changes, metadata={"credential_changed": bool(getattr(serializer, "credential_changed", False))},
            )
            if source.enabled and (
                getattr(serializer, "credential_changed", False) or not was_enabled
                or (source.provides_history and not had_history)
            ):
                # A fresh key, a source switched back on, or history added to it: start now, not at the next tick.
                queue_sync(source)
            if had_forecast and not source.provides_forecast:
                source.forecast_points.all().delete()
            elif source.enabled and source.provides_forecast and (
                not had_forecast or not was_enabled or getattr(serializer, "credential_changed", False)
            ):
                queue_forecast_refresh(source, force=True)
        return Response(self.get_serializer(source).data)

    def destroy(self, request, *args, **kwargs):
        source = self.get_object()
        self._refuse_if_zev_disabled(source)
        readings = source.readings.count()
        display = source.display_name
        zev_id = str(source.zev_id)
        with transaction.atomic():
            _audit(
                request, "delete", source, f"Deleted the energy data source for {display} and its {readings} reading(s).",
                metadata={"zev_id": zev_id, "readings_deleted": readings, "provider": source.provider},
            )
            live_store.drop_sm_access(source.pk)
            source.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ---- actions ----

    @staticmethod
    def _capabilities_of(point, *, held_by_participant: bool) -> list[str]:
        """What a metering point can offer: history behind the meter, live anywhere active, a forecast for a producer."""
        capabilities = []
        if held_by_participant and point.has_behind_meter_generation:
            capabilities.append("history")
        if point.is_active:
            capabilities.append("live")
            if point.meter_type in PRODUCTION_METER_TYPES:
                capabilities.append("forecast")
        return capabilities

    @staticmethod
    def _sources_by_capability(point) -> dict:
        sources = list(point.supplementary_sources.all())
        return {
            name: next((str(s.pk) for s in sources if getattr(s, f"provides_{name}")), None)
            for name in ("history", "live", "forecast")
        }

    @action(detail=False, methods=["get"])
    def eligible(self, request):
        """The metering points the signed-in user personally holds today, each with its source id.

        This is what "My metering points" offers to connect. Without the live flag only the flagged
        (behind-the-meter) points are listed, as before. With it, every held metering point is listed with
        the capabilities it qualifies for and its sources per capability; ``source`` stays the history
        source id. It lists what the signed-in user holds as a participant, whatever their role: an admin
        who is also linked to a participant gets those meters too, and one who is not gets nothing (an
        admin otherwise connects on a participant's behalf from the support view).
        """
        live = permissions.live_feature_enabled()
        filters = {
            "participant__user": request.user,
            "allocation_mode": AllocationMode.PERSONAL,
            "metering_point__zev__disabled_at__isnull": True,
        }
        if not live:
            filters["metering_point__has_behind_meter_generation"] = True
        assignments = (
            active_on(
                MeteringPointAssignment.objects.filter(**filters).filter(access.live_participant_q(prefix="participant__")),
                timezone.localdate(),
            )
            .select_related("metering_point__zev", "participant")
            .prefetch_related("metering_point__supplementary_sources")
            .order_by("metering_point__meter_id", "id")
        )
        rows = []
        for assignment in assignments:
            point = assignment.metering_point
            sources = self._sources_by_capability(point)
            history = next((s for s in point.supplementary_sources.all() if s.provides_history), None)
            row = {
                "metering_point": str(point.pk),
                "meter_id": point.meter_id,
                "zev": str(point.zev_id),
                "zev_name": point.zev.name,
                "participant": str(assignment.participant_id),
                "source": str(history.pk) if history and history.participant_id == assignment.participant_id else None,
            }
            if live:
                row["eligible_capabilities"] = self._capabilities_of(point, held_by_participant=True)
                row["sources"] = sources
            rows.append(row)
        return Response(rows)

    @action(detail=False, methods=["get"], url_path="zev-eligible")
    def zev_eligible(self, request):
        """Metering points of a ZEV that nobody holds personally today, and whether its connection point is free.

        For managers (and admins) connecting ZEV-operated meters and the grid connection point.
        """
        if not permissions.live_feature_enabled():
            raise Http404
        zev_id = parse_optional_uuid(request.query_params.get("zev_id"), "zev_id")
        if zev_id is None:
            raise ValidationError({"zev_id": ["This field is required."]})
        zev = Zev.objects.filter(pk=zev_id).first()
        if zev is None or not (request.user.is_admin or access.can_view(request.user, zev)):
            raise Http404
        if not request.user.is_admin and not access.can_manage(request.user, zev):
            raise PermissionDenied("Only a manager of the ZEV can connect ZEV-operated meters.")
        held = active_on(
            MeteringPointAssignment.objects.filter(
                metering_point__zev=zev, allocation_mode=AllocationMode.PERSONAL
            ),
            timezone.localdate(),
        ).values("metering_point_id")
        points = (
            MeteringPoint.objects.filter(zev=zev, is_active=True)
            .exclude(pk__in=held)
            .prefetch_related("supplementary_sources")
            .order_by("meter_id")
        )
        connection = SupplementarySource.objects.filter(zev=zev, target=SourceTarget.CONNECTION_POINT).first()
        return Response({
            "zev": str(zev.pk),
            "metering_points": [
                {
                    "metering_point": str(point.pk),
                    "meter_id": point.meter_id,
                    "meter_type": point.meter_type,
                    "eligible_capabilities": self._capabilities_of(point, held_by_participant=False),
                    "sources": self._sources_by_capability(point),
                }
                for point in points
            ],
            "connection_point": {
                "available": zev.zev_type == "zev" and connection is None,
                "source": str(connection.pk) if connection else None,
            },
        })

    @action(detail=True, methods=["post"])
    def disconnect(self, request, pk=None):
        """Stop syncing and drop the credential or token; the readings are kept."""
        with transaction.atomic():
            source = self._locked_connection()
            source.disconnect()
            source.save()
            _audit(
                request, "disconnect", source, f"Disconnected the energy data source for {source.display_name}.",
                metadata={"reason": "requested"},
            )
        return Response(self.get_serializer(source).data)

    @action(detail=True, methods=["post"])
    def purge(self, request, pk=None):
        """Delete readings, all of them or a range of civil dates."""
        source = self.get_object()
        self._refuse_if_zev_disabled(source)
        serializer = PurgeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        start, end = serializer.validated_data.get("date_from"), serializer.validated_data.get("date_to")
        readings = source.readings.all()
        if start:
            readings = readings.filter(timestamp__gte=period_start_dt(start))
        if end:
            readings = readings.filter(timestamp__lt=period_end_exclusive_dt(end))
        with transaction.atomic():
            deleted, _ = readings.delete()
            if not source.readings.exists():
                # Nothing is left to be missing from.
                source.covers_from = None
                source.synced_through = None
                source.save(update_fields=["covers_from", "synced_through", "updated_at"])
            _audit(
                request, "purge", source, f"Deleted {deleted} reading(s) of the energy data source for "
                f"{source.display_name}.",
                metadata={"readings_deleted": deleted, "date_from": start, "date_to": end},
            )
        return Response({"deleted": deleted})

    def _require_history(self, source):
        if not source.provides_history:
            raise ValidationError({"detail": HISTORY_REFUSED})

    def _pull_provider(self, source):
        provider = PROVIDERS.get(source.provider)
        if source.provider == SupplementaryProvider.PUSH or provider is None:
            raise ValidationError({"detail": "Only sources that pull from a vendor can do this."})
        return provider

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        """Exchange the stored key and read an hour of data, one live sample or the forecast. Never echoes a credential or a vendor response."""
        source = self.get_object()
        self._refuse_if_zev_disabled(source)
        pulls_live = source.provides_live and source.provider != SupplementaryProvider.PUSH
        if source.provider == SupplementaryProvider.FORECAST_SOLAR:
            return self._test_forecast_solar(source)
        pulls_forecast = source.provides_forecast
        if not (source.provides_history or pulls_live or pulls_forecast):
            self._require_history(source)
        provider = self._pull_provider(source)
        if not source.enabled:
            raise ValidationError({"detail": "This source is disconnected."})
        try:
            if source.provides_history:
                provider.check(source)
            if pulls_live:
                provider.check_live(source)
            if pulls_forecast:
                provider.check_forecast(source)
        except ProviderAuthError as exc:
            sync_service.record_failure(source, SupplementaryStatus.RECONNECT_REQUIRED, str(exc))
            raise ValidationError({"detail": str(exc)}) from None
        except ProviderError as exc:
            raise ValidationError({"detail": str(exc)}) from None
        return Response({"ok": True})

    @staticmethod
    def _test_forecast_solar(source):
        """forecast.solar has no key to test: fetch and store the forecast now (it uses the hourly call budget)."""
        if not source.enabled:
            raise ValidationError({"detail": "This source is disconnected."})
        result = refresh_forecast_source_impl(source.pk, force=True)
        if result.get("skipped") == "budget":
            raise ValidationError({"detail": "forecast.solar's hourly call budget is used up. Try again later."})
        if result.get("error"):
            source.refresh_from_db(fields=["last_error"])
            raise ValidationError({"detail": source.last_error or "The forecast could not be fetched."})
        return Response({"ok": True})

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        """Queue a sync (history) or a forecast refresh now. At most one request per source every five minutes."""
        source = self.get_object()
        self._refuse_if_zev_disabled(source)
        if not source.provides_history:
            if not source.provides_forecast:
                self._require_history(source)
        else:
            self._pull_provider(source)
        if not source.enabled:
            raise ValidationError({"detail": "This source is disconnected."})
        if source.status == SupplementaryStatus.RECONNECT_REQUIRED:
            raise ValidationError({"detail": "Enter the API key again before syncing."})
        if not cache.add(f"supplementary-sync-requested:{source.pk}", 1, timeout=SYNC_COOLDOWN_S):
            response = Response({"detail": "A sync was requested a moment ago. Try again in a few minutes."},
                                status=status.HTTP_429_TOO_MANY_REQUESTS)
            response["Retry-After"] = str(SYNC_COOLDOWN_S)
            return response
        if source.provides_history:
            sync_supplementary_source.delay(str(source.pk))
        if source.provides_forecast:
            refresh_forecast_source.delay(str(source.pk), force=True)
        return Response({"queued": True}, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=["get"])
    def reconciliation(self, request, pk=None):
        """Day-by-day comparison with the official meter for the newest 14 comparable days."""
        source = self.get_object()
        self._require_history(source)
        return Response(reconcile_service.reconcile(source, days=14, include_days=True))

    @extend_schema(request=None, responses={
        200: inline_serializer("RotatedPushToken", fields={
            "push_token": serializers.CharField(), "push_token_prefix": serializers.CharField(),
        }),
        400: SupplementarySourceErrorSerializer,
    })
    @action(detail=True, methods=["post"], url_path="rotate-push-token")
    def rotate_push_token(self, request, pk=None):
        """Issue a new push token, returned once. The old one stops working at once."""
        with transaction.atomic():
            lock_credential_issuer(request)
            source = self._locked_connection()
            if source.provider != "push":
                raise ValidationError({"detail": "Only push sources have a push token."})
            if source.blocks_inactive_meter(
                source.metering_point, live=source.provides_live, forecast=source.provides_forecast,
            ):
                raise InactiveSourceMeter()
            token = source.issue_push_token()
            if not source.enabled:
                # Asking for a fresh token is asking to receive again.
                source.enabled = True
            source.save()
            _audit(
                request, "rotate_push_token", source,
                f"Issued a new push token for the energy data source of {source.display_name}.",
            )
        return Response({
            "push_token": token,
            "push_token_prefix": source.push_token_prefix,
            "provides_history": source.provides_history,
            "provides_live": source.provides_live,
        })

    @action(detail=True, methods=["post"], url_path="revoke-push-token")
    def revoke_push_token(self, request, pk=None):
        """Drop the push token. The source and its readings stay; rotate issues a new token."""
        with transaction.atomic():
            source = self._locked_connection()
            if source.provider != "push":
                raise ValidationError({"detail": "Only push sources have a push token."})
            if not source.push_token_prefix:
                raise ValidationError({"detail": "This source has no push token."})
            prefix = source.push_token_prefix
            source.revoke_push_token()
            source.save()
            _audit(
                request, "revoke_push_token", source,
                f"Revoked the push token of the energy data source of {source.display_name}.",
                metadata={"prefix": prefix},
            )
        return Response(self.get_serializer(source).data)

    @staticmethod
    def _require_csv_source(source):
        if not source.provides_history:
            raise PermissionDenied(HISTORY_REFUSED)
        if not source.enabled:
            raise PermissionDenied("Source is disabled.")

    @extend_schema(
        parameters=[OpenApiParameter("dry_run", OpenApiTypes.BOOL, default=False)],
        request={"multipart/form-data": CsvUploadSerializer},
        responses={
            200: IngestResultSerializer,
            400: OpenApiResponse(OpenApiTypes.OBJECT, description="File errors, coded CSV errors or rejected readings."),
        },
    )
    @action(detail=True, methods=["post"], url_path="import-csv", parser_classes=[MultiPartParser, FormParser])
    def import_csv(self, request, pk=None):
        """Upload readings as CSV. All-or-nothing. Use ``?dry_run=true`` to validate only."""
        source = self.get_object()
        self._refuse_if_zev_disabled(source)
        self._require_csv_source(source)
        upload = CsvUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        dry_run = request.query_params.get("dry_run", "").lower() in ("1", "true", "yes")
        rows, lines = parse_csv(upload.validated_data["file"])

        with nullcontext() if dry_run else transaction.atomic():
            if not dry_run:
                source = self._locked_connection()
                self._require_csv_source(source)
            result = ingest_service.ingest(source, rows, dry_run=dry_run, all_or_nothing=True)
            if not dry_run and not result.rejected:
                _audit(
                    request, "import_csv", source,
                    f"Imported {result.accepted} reading(s) from CSV for {source.display_name}.",
                    metadata={"accepted": result.accepted, "updated": result.updated,
                              "dropped_outside_assignment": result.dropped_outside_assignment},
                )
        if result.rejected:
            for item in result.rejected:
                item["line"] = lines[item["index"]]
            return Response(
                {"detail": "The file has invalid rows; nothing was imported.", **result.as_dict()},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(result.as_dict())


def _csv_error(reason, line, detail, **params):
    return ValidationError({
        "code": f"supplementary_csv_{reason}", "detail": f"Line {line}: {detail}", "params": {"line": line, **params},
    })


def _csv_header(stream):
    """Only the parsed headings identify the separator. Quoted fields may contain either punctuation."""
    required = {"timestamp", *ingest_service.VALUE_FIELDS}
    missing = required
    candidates = []
    malformed = False
    for delimiter in (",", ";"):
        stream.seek(0)
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        try:
            header = [name.strip().lower() for name in next(reader, [])]
        except csv.Error:
            malformed = True
            continue
        absent = required.difference(header)
        if not absent:
            candidates.append((delimiter, header))
        elif len(absent) < len(missing):
            missing = absent
    if not candidates:
        if malformed and missing == required:
            raise _csv_error("syntax", 1, "Cannot read the header. Check the quoting and field lengths.")
        columns = ", ".join(sorted(missing))
        raise _csv_error("header", 1, f"Missing column(s): {columns}.", columns=columns)
    delimiter, header = candidates[0]
    if len(candidates) > 1 or "" in header[:-1] or len(set(header)) != len(header):
        raise _csv_error("header", 1, "Use unique column names and one separator.")
    stream.seek(0)
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    next(reader)  # Consume the whole logical header, including quoted newlines.
    return reader, header, 1 + max(header.index(field) for field in required)


def parse_csv(upload) -> tuple[list[dict], list[int]]:
    """Validate record boundaries before mapping fields. Keep physical start lines for the UI."""
    if upload.size > CSV_MAX_BYTES:
        raise ValidationError({"file": [f"The file is larger than {CSV_MAX_BYTES // (1024 * 1024)} MB."]})
    try:
        text = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError({"file": ["The file must be UTF-8 text."]}) from None
    reader, header, required_width = _csv_header(io.StringIO(text, newline=""))
    rows, lines = [], []
    try:
        while True:
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            # A spreadsheet may omit trailing optional cells or leave a final spare column empty.
            if len(row) > len(header) or len(row) < required_width:
                raise _csv_error(
                    "width", line,
                    f"Expected {len(header)} fields, found {len(row)}. Quote decimal commas or use semicolons.",
                    expected=len(header), actual=len(row),
                )
            if not header[-1] and len(row) == len(header) and row[-1].strip():
                raise _csv_error("header", line, "A column with data has no name.")
            if len(rows) >= settings.SUPPLEMENTARY_CSV_MAX_ROWS:
                raise ValidationError({"file": [f"The file has more than {settings.SUPPLEMENTARY_CSV_MAX_ROWS} rows."]})
            rows.append(dict(zip(header, row, strict=False)))
            lines.append(line)
    except csv.Error:
        raise _csv_error("syntax", line, "Cannot read this CSV record. Check the quoting and field lengths.") from None
    if not rows:
        raise ValidationError({"file": ["The file has no rows."]})
    return rows, lines


class SupplementaryIngestView(FeatureGatedMixin, APIView):
    """``POST /api/v1/metering/supplementary/ingest/``: push readings for one source."""

    authentication_classes = [SupplementaryPushAuthentication]
    permission_classes = [IsPushSource]
    throttle_classes = [SupplementaryPushThrottle]
    parser_classes = [JSONParser]

    @extend_schema(request=IngestSerializer, responses={200: IngestResultSerializer})
    def post(self, request):
        if not request.auth.provides_history:
            raise PermissionDenied(HISTORY_REFUSED)
        serializer = IngestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rows = serializer.validated_data["readings"]
        if len(rows) > settings.SUPPLEMENTARY_INGEST_MAX_ROWS:
            raise ValidationError(
                {"readings": [f"At most {settings.SUPPLEMENTARY_INGEST_MAX_ROWS} readings per request."]}
            )
        source = request.auth
        return Response(ingest_service.ingest(source, rows).as_dict())


class OwnSeriesView(FeatureGatedMixin, APIView):
    """``GET /api/v1/metering/supplementary/zevs/{zev_id}/own-series/``: a participant's own-system series.

    Query: ``date_from`` and ``date_to`` (civil, inclusive, required), ``bucket`` (``quarter``, ``hour``
    or ``day``, default ``day``) and, for a manager, viewer or admin, ``participant_id``. Gated on the
    supplementary flag only, so the page works with history alone. Display only (ADR 0030).
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", OpenApiTypes.DATE, required=True),
            OpenApiParameter("date_to", OpenApiTypes.DATE, required=True),
            OpenApiParameter("bucket", OpenApiTypes.STR, enum=list(own_series.BUCKETS)),
            OpenApiParameter("participant_id", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request, zev_id):
        zev = readable_zev(request.user, zev_id)
        dates = {}
        for name in ("date_from", "date_to"):
            dates[name] = parse_optional_date(request.query_params.get(name), name)
            if dates[name] is None:
                raise ValidationError({name: ["This field is required."]})
        participant_id = parse_optional_uuid(request.query_params.get("participant_id"), "participant_id")
        ids = own_series.participant_ids_for(request.user, zev, participant_id)
        payload = own_series.own_series(ids, dates["date_from"], dates["date_to"], request.query_params.get("bucket", "day"))
        payload["participant_id"] = str(ids[0]) if len(ids) == 1 else None
        return Response(payload)
