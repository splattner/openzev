"""Tenant projections. A central intake, its size and its transport ID stay private."""

import re

from django.db.models import Case, Prefetch, Q, When
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import HasZevAccess
from accounts.throttling import ApiKeyRateThrottle, ImportThrottle
from zev import access
from zev.models import Zev

from . import intake, routing
from .models import SdatDelivery, SdatIntake, SdatRoute


class Scope(serializers.Serializer):
    zev_id = serializers.UUIDField()


class Upload(Scope):
    route_id = serializers.UUIDField()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    length = serializers.IntegerField(min_value=1)
    sha256 = serializers.RegexField(r"\A[0-9a-f]{64}\Z")
    receipt_ref = serializers.UUIDField(required=False)


class Mapping(serializers.Serializer):
    proposal_id = serializers.UUIDField()
    point_id = serializers.UUIDField()


def validated(serializer, data):
    values = serializer(data=data)
    values.is_valid(raise_exception=True)
    return values.validated_data


def _visible(request, zev_id):
    check = access.can_view if request.method in {"GET", "HEAD"} else access.can_manage
    if not check(request.user, zev_id):
        raise Http404


def _central():
    """Pickups with something to show. Keep a completed result after its original is gone."""
    now = timezone.now()
    return SdatDelivery.objects.select_related("intake__route", "zev").filter(
        Q(consumed_at__isnull=False) | Q(
            intake__purged_at=None, intake__route__revoked_at=None, intake__route__valid_to__gt=now,
        ),
        intake__zev=None, intake__state="stored", intake__expires_at__gt=now,
    )


def _lookup(request, pk):
    item = SdatIntake.objects.filter(pk=pk, channel="web").first()
    if item:
        _visible(request, item.zev_id)
        return item, item.deliveries.first()
    delivery = get_object_or_404(_central(), pk=pk)
    _visible(request, delivery.zev_id)
    return delivery.intake, delivery


def _status(user, item, delivery):
    web = item.channel == "web"
    key = item.pk if web else delivery.pk
    zev = item.zev if web else delivery.zev
    can_write = access.can_manage(user, zev) and not zev.is_disabled
    if item.state != "stored":
        delivery = None
    state, consumer_error = item.state, delivery.consumer_error if delivery else ""
    waiting = bool(consumer_error and not delivery.consumed_at)
    usable, proposals = bool(delivery), []
    if delivery and not item.purged_at and not delivery.consumed_at:
        try:
            routing.authorise(item, item.route, delivery.manifest)
        except intake.Refused as exc:
            if not web:
                raise Http404
            usable, consumer_error = False, exc.code
        else:
            if consumer_error == "mapping":
                state, consumer_error = "needs_mapping", ""
                proposals = [p for p in delivery.proposals if not p.get("point_id")]
    actions = []
    if can_write and not item.purged_at:
        if web and (waiting or item.state in {"receiving", "queued", "inspecting", "failed"}):
            actions.append("cancel")
        if web and item.state == "receiving" and item.actor_id == user.pk:
            actions.append("chunks" if item.offset < item.length else "complete")
        if (web and item.state == "failed") or (usable and delivery.can_retry_readings):
            actions.append("resume")
        if proposals:
            actions.append("map")
    return {
        "id": key, "state": state, "error": item.error if web else "", "actions": actions,
        "length": item.length if web else 0, "offset": item.offset if web else 0,
        "chunk_limit": intake.CHUNK_LIMIT,
        "upload_sha256": item.sha256 if "chunks" in actions else None,
        "received_at": item.received_at, "proposals": proposals,
        "processing": bool(usable and delivery.consumer == "readings" and not delivery.consumed_at
                           and not delivery.consumer_error and not item.purged_at),
        "consumer_error": consumer_error,
        "consumed_at": delivery.consumed_at if delivery else None,
        "result_id": delivery.result_id if delivery else None,
    }


class IntakeViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, HasZevAccess]
    throttle_classes = [ApiKeyRateThrottle]

    def get_throttles(self):
        throttles = super().get_throttles()
        if self.action == "create":
            throttles.append(ImportThrottle())
        return throttles

    lookup_value_converter = "uuid"

    def handle_exception(self, exc):
        if isinstance(exc, intake.Refused):
            return Response({"code": exc.code, "detail": "SDAT request refused."}, status=exc.status)
        return super().handle_exception(exc)

    def list(self, request):
        zev_id = validated(Scope, request.query_params)["zev_id"]
        _visible(request, zev_id)
        now = timezone.now()
        routes = SdatRoute.objects.filter(
            web_enabled=True, valid_from__lte=now, valid_to__gt=now, revoked_at=None,
            mandates__zev_id=zev_id, mandates__revoked_at=None,
            mandates__valid_from__lte=now, mandates__valid_to__gt=now,
        ).values("id", "process", "document_type", "profile", "sender").distinct()
        sessions = SdatIntake.objects.filter(zev_id=zev_id).select_related(
            "zev", "route", "actor",
        ).prefetch_related(Prefetch("deliveries", SdatDelivery.objects.defer("manifest"))).order_by(
            Case(When(deliveries__consumer_error="mapping", then=0), default=1), "-created_at", "pk",
        )[:50]
        items = [_status(request.user, item, next(iter(item.deliveries.all()), None)) for item in sessions]
        # A manifest can list thousands of blocks. Load it only to recheck unfinished work.
        central = _central().filter(zev_id=zev_id).defer("manifest").order_by(
            Case(When(consumer_error="mapping", then=0), default=1), "-intake__created_at", "pk",
        )
        remaining = 50
        for delivery in central.iterator(chunk_size=50):
            try:
                items.append(_status(request.user, delivery.intake, delivery))
            except Http404:
                continue
            remaining -= 1
            if not remaining:
                break
        can_upload = access.can_manage(request.user, zev_id) and Zev.objects.filter(pk=zev_id, disabled_at=None).exists()
        return Response({"routes": list(routes) if can_upload else [], "items": items})

    def create(self, request):
        data = validated(Upload, request.data)
        zev_id = data.pop("zev_id")
        _visible(request, zev_id)
        if data["period_start"] > data["period_end"]:
            raise intake.Refused("invalid_period", 400)
        item = intake.reserve(request=request, zev=get_object_or_404(Zev, pk=zev_id), **data)
        return Response(_status(request.user, item, None), status=201)

    def retrieve(self, request, pk=None):
        return Response(_status(request.user, *_lookup(request, pk)))

    @action(detail=True, methods=["put"])
    def chunks(self, request, pk=None):
        item, _ = _lookup(request, pk)
        match = re.fullmatch(r"bytes ([0-9]{1,9})-([0-9]{1,9})/([0-9]{1,9})", request.headers.get("Content-Range", ""))
        if item.actor_id != request.user.pk:
            raise Http404
        if not match or request.content_type != "application/octet-stream" or not item.zev_id:
            raise intake.Refused("invalid_chunk", 400)
        start, end, total = map(int, match.groups())
        length = end - start + 1
        if not 0 < length <= intake.CHUNK_LIMIT or request.headers.get("Content-Length") != str(length):
            raise intake.Refused("invalid_chunk", 400)
        data = request.read(length + 1)
        if len(data) != length:
            raise intake.Refused("invalid_chunk", 400)
        item = intake.append(pk, start, total, request.headers.get("X-Chunk-SHA256", ""), data)
        return Response(_status(request.user, item, None))

    def _command(self, request, pk):
        item, delivery = _lookup(request, pk)
        if self.action == "mappings":
            if not delivery:
                raise Http404
            routing.confirm(delivery, request=request, **validated(Mapping, request.data))
            delivery.refresh_from_db()
        elif self.action == "resume" and delivery and item.state == "stored":
            from .jobs import retry_consumer

            retry_consumer(delivery, request)
            delivery.refresh_from_db()
        elif item.zev_id is None:
            raise Http404
        elif self.action == "complete":
            if item.actor_id != request.user.pk:
                raise Http404
            item = intake.seal(item, request)
        else:
            item = intake.control(item, self.action, request)
        body = _status(request.user, item, delivery)
        location = reverse("sdat-intake-detail", kwargs={"pk": body["id"]})
        return Response(body, status=200 if self.action == "cancel" else 202, headers={"Location": location})

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self._command(request, pk)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._command(request, pk)

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        return self._command(request, pk)

    @action(detail=True, methods=["get", "post"])
    def mappings(self, request, pk=None):
        if request.method == "GET":
            return Response(_status(request.user, *_lookup(request, pk))["proposals"])
        return self._command(request, pk)
