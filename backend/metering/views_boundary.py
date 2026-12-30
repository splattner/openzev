"""Scoped grid reading imports and comparison settings. No invoice mutations."""

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasZevAccess
from accounts.throttling import ApiKeyRateThrottle, ImportThrottle
from audit.models import AuditActionCategory
from audit.services import record_audit_event
from config.api_errors import ApiErrorSerializer
from zev import access
from zev.locks import lock_meter_identities
from zev.models import MeteringPoint, Zev, ZevType
from zev.scoping import assert_zev_not_disabled

from .boundary import BoundaryError, parse_delivery, process_delivery, release_unused_meters
from .models import BoundaryMeter, BoundaryReading, ReconciliationProfile
from .reconciliation import reconcile_period


class ProfileInput(serializers.Serializer):
    id = serializers.UUIDField()
    valid_from = serializers.DateField(allow_null=True)
    valid_to = serializers.DateField(allow_null=True)
    signed = serializers.BooleanField()


class WithdrawalInput(serializers.Serializer):
    batch_id = serializers.UUIDField()
    expected_count = serializers.IntegerField(min_value=1)


def _community(user, zev_id, *, write=False, lock=False):
    zevs = Zev.objects.all()
    if lock:
        zevs = zevs.select_for_update(no_key=True)
    zev = get_object_or_404(zevs, pk=zev_id, zev_type=ZevType.ZEV)
    if lock:
        access.refresh_write_access(user, zev)
    if write:
        if not access.can_manage(user, zev):
            raise PermissionDenied
        assert_zev_not_disabled(user, zev)
    elif not access.can_view(user, zev):
        raise PermissionDenied
    return zev


class GridPeriod(serializers.Serializer):
    period_start = serializers.DateField()
    period_end = serializers.DateField()


class GridBalanceView(APIView):
    permission_classes = [IsAuthenticated, HasZevAccess]

    @extend_schema(parameters=[GridPeriod], responses={200: dict, 400: ApiErrorSerializer})
    def get(self, request, zev_id):
        zev = _community(request.user, zev_id)
        period = GridPeriod(data=request.query_params)
        if period.is_valid():
            start = period.validated_data["period_start"]
            end = period.validated_data["period_end"]
            if 1900 <= start.year and end.year <= 9998 and 0 <= (end - start).days < 366:
                return Response(reconcile_period(zev, start, end))
        return Response({"code": "boundary_period", "detail": "Supply a period of 1–366 days."}, status=400)


class BoundaryView(APIView):
    permission_classes = [IsAuthenticated, HasZevAccess]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ApiKeyRateThrottle(), ImportThrottle()]
        return super().get_throttles()

    def get(self, request, zev_id):
        zev = _community(request.user, zev_id)
        meters = []
        for point in zev.metering_points.select_related("reconciliation_profile"):
            profile = getattr(point, "reconciliation_profile", None)
            meters.append({
                "id": str(point.pk), "meter_id": point.meter_id, "meter_type": point.meter_type,
                "valid_from": profile.valid_from if profile else None,
                "valid_to": profile.valid_to if profile else None,
                "signed": profile.signed if profile else False,
            })
        batches = (
            BoundaryReading.objects.filter(meter__zev=zev)
            .values("batch_id", "filename", identity=F("meter__meter_id"))
            .annotate(count=Count("id", filter=Q(current=True)), created_at=Max("created_at"))
            .order_by("-created_at", "batch_id")
        )
        page = Paginator(batches, 10).get_page(request.query_params.get("page", 1))
        history = list(page)
        for row in history:
            row["meter_id"] = row.pop("identity")
        return Response({
            "meters": meters, "batches": history, "page": page.number, "batch_count": page.paginator.count,
        })

    @extend_schema(responses={200: dict, 400: ApiErrorSerializer, 429: ApiErrorSerializer})
    def post(self, request, zev_id):
        zev = _community(request.user, zev_id, write=True)
        try:
            delivery = parse_delivery(request.FILES.get("file"))
            token = request.data.get("preview_token")
            if token is None:
                result, _, _ = process_delivery(zev, request.user, delivery, None)
            else:
                if not isinstance(token, str) or not token.isascii() or len(token) > 4096:
                    raise BoundaryError("boundary_stale", "Invalid grid preview.")
                with transaction.atomic():
                    # Registering or reclaiming an ID takes the identity lock before the ZEV (ADR 0042).
                    registering = not BoundaryMeter.objects.filter(
                        zev=zev, meter_id=delivery.meter_id, released=False,
                    ).exists()
                    if registering:
                        lock_meter_identities()
                    zev = _community(request.user, zev_id, write=True, lock=True)
                    result, batch_id, meter = process_delivery(zev, request.user, delivery, token, registering=registering)
                    if batch_id:
                        counts = {key: result[key] for key in ("added", "changed", "estimated", "unchanged")}
                        record_audit_event(
                            request=request, zev=zev, action_category=AuditActionCategory.IMPORT,
                            action_type="boundary.import", target_type="metering.BoundaryMeter",
                            target_id=str(meter.pk), target_display=meter.meter_id,
                            summary="Imported grid meter readings.",
                            metadata={"batch_id": str(batch_id), **counts},
                        )
        except BoundaryError as exc:
            return Response(exc.payload, status=400)
        return Response(result)

    @extend_schema(request=ProfileInput, responses={204: None, 400: ApiErrorSerializer})
    @transaction.atomic
    def put(self, request, zev_id):
        form = ProfileInput(data=request.data)
        if not form.is_valid():
            return Response({"code": "boundary_profile", "detail": "Invalid grid comparison settings."}, status=400)
        zev = _community(request.user, zev_id, write=True, lock=True)
        values = dict(form.validated_data)
        point = get_object_or_404(MeteringPoint.objects.select_for_update(no_key=True), pk=values.pop("id"), zev=zev)
        try:
            ReconciliationProfile(metering_point=point, **values).clean()
        except ValidationError as exc:
            return Response({"code": "boundary_profile", "detail": exc.messages[0]}, status=400)
        if any(values.values()):
            ReconciliationProfile.objects.update_or_create(metering_point=point, defaults=values)
        else:
            ReconciliationProfile.objects.filter(metering_point=point).delete()
        record_audit_event(
            request=request, zev=zev, action_category=AuditActionCategory.METERING,
            action_type="boundary.profile", target_type="zev.MeteringPoint",
            target_id=str(point.pk), target_display=point.meter_id,
            summary="Updated grid comparison settings.", metadata=form.data,
        )
        return Response(status=204)

    @extend_schema(parameters=[WithdrawalInput], responses={204: None, 400: ApiErrorSerializer, 409: ApiErrorSerializer})
    @transaction.atomic
    def delete(self, request, zev_id):
        zev = _community(request.user, zev_id, write=True, lock=True)
        form = WithdrawalInput(data=request.query_params)
        if not form.is_valid():
            return Response({"code": "boundary_withdrawal", "detail": "Invalid batch ID or count."}, status=400)
        batch_id = form.validated_data["batch_id"]
        meter = get_object_or_404(
            BoundaryMeter.objects.filter(zev=zev, readings__batch_id=batch_id).distinct(),
        )
        rows = meter.readings.filter(current=True, batch_id=batch_id)
        if rows.count() != form.validated_data["expected_count"]:
            return Response({"code": "boundary_withdrawal", "detail": "Review the updated batch."}, status=409)
        count = rows.update(current=False)
        release_unused_meters([meter.pk])
        record_audit_event(
            request=request, zev=zev, action_category=AuditActionCategory.METERING,
            action_type="boundary.withdraw", target_type="metering.BoundaryMeter", target_id=str(meter.pk),
            target_display=meter.meter_id, summary="Withdrew grid meter readings.",
            metadata={"batch_id": str(batch_id), "count": count},
        )
        return Response(status=204)
