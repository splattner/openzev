from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from allocation.validity import period_start_dt, wall_clock
from tariffs.models import EnergyType

from .prices import STEP, price_slots, quarter_start
from .tokens import HasPriceFeedToken, PriceFeedAuthentication, PriceFeedThrottle


class PriceQuery(serializers.Serializer):
    component = serializers.ChoiceField(choices=EnergyType.choices, default=EnergyType.GRID)
    vat = serializers.ChoiceField(choices=["incl", "excl"], default="incl")

    def validate(self, attrs):
        for key in self.initial_data:
            if key not in (*self.fields, "format") or len(self.initial_data.getlist(key)) != 1:
                raise serializers.ValidationError("Unknown or repeated query parameter.")
        return attrs


class WindowBound(serializers.CharField):
    def to_internal_value(self, data):
        text = super().to_internal_value(data)
        try:
            if len(text) == 10:
                instant = period_start_dt(date.fromisoformat(text))
            else:
                instant = datetime.fromisoformat(text)
                if instant.tzinfo is None:
                    raise ValueError
                instant = instant.astimezone(UTC)
            if 1 < instant.year < 9999:
                return instant
        except (ValueError, OverflowError):
            pass
        raise serializers.ValidationError("Use YYYY-MM-DD (Swiss midnight) or an ISO 8601 timestamp with offset.")


class SeriesQuery(PriceQuery):
    to = WindowBound(required=False)
    resolution = serializers.ChoiceField(choices=["exact", "15m"], default="exact")

    def get_fields(self):
        return {**super().get_fields(), "from": WindowBound(required=False)}

    def validate(self, attrs):
        super().validate(attrs)
        start = attrs.pop("from", quarter_start(timezone.now()))
        end = attrs.pop("to", start + timedelta(hours=48))
        if not start < end <= start + timedelta(days=7):
            raise serializers.ValidationError("The window must be positive and at most 168 hours.")
        return {**attrs, "start": start, "end": end}


class PlainRenderer(BaseRenderer):
    media_type = "text/plain"
    format = "plain"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        # Errors must never look like a price to a numeric client.
        return format(data, "f").encode() if isinstance(data, Decimal) else b""


class CurrentPrice(serializers.Serializer):
    price = serializers.FloatField()
    unit = serializers.CharField()
    valid_from = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    component = serializers.CharField()
    vat = serializers.CharField()


class Slot(serializers.Serializer):
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    price = serializers.FloatField()


class PriceUnavailable(serializers.Serializer):
    detail = serializers.CharField()
    complete = serializers.BooleanField()


@method_decorator(never_cache, name="dispatch")
class FeedView(APIView):
    authentication_classes = [PriceFeedAuthentication]
    permission_classes = [HasPriceFeedToken]
    throttle_classes = [PriceFeedThrottle]
    renderer_classes = [JSONRenderer]


class CurrentView(FeedView):
    renderer_classes = [JSONRenderer, PlainRenderer]

    @extend_schema(
        parameters=[PriceQuery],
        responses={
            (200, "application/json"): CurrentPrice, (200, "text/plain"): str,
            (404, "application/json"): PriceUnavailable, (404, "text/plain"): {"type": "string", "maxLength": 0},
        },
    )
    def get(self, request):
        query = PriceQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        now = timezone.now()
        start = quarter_start(now)
        for left, right, price in price_slots(request.auth.zev, **query.validated_data, start=start, end=start + STEP):
            if left <= now < right and price is not None:
                if request.accepted_renderer.format == "plain":
                    return Response(price)
                return Response({
                    "price": price, "unit": "CHF/kWh", **query.validated_data,
                    "valid_from": wall_clock(left).isoformat(), "valid_until": wall_clock(right).isoformat(),
                })
        return Response({"detail": "No published price for this interval.", "complete": False}, status=404)


class SeriesView(FeedView):
    @extend_schema(
        parameters=[
            PriceQuery,
            OpenApiParameter("from", str, description="Inclusive YYYY-MM-DD (Swiss midnight) or ISO timestamp with offset."),
            OpenApiParameter("to", str, description="Exclusive bound. Default 48 hours after start, maximum 168."),
            OpenApiParameter("resolution", str, enum=["exact", "15m"], default="exact",
                             description="15m omits clipped quarters and quarters with a price change."),
            OpenApiParameter("X-Price-Feed-Complete", bool, location="header", response=True),
        ],
        responses=Slot(many=True),
    )
    def get(self, request):
        query = SeriesQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = []
        complete = True
        params = dict(query.validated_data)
        whole_quarters = params.pop("resolution") == "15m"
        for start, end, price in price_slots(request.auth.zev, **params):
            if price is None or (whole_quarters and end - start != STEP):
                complete = False
                continue
            rows.append({"start": wall_clock(start).isoformat(), "end": wall_clock(end).isoformat(), "price": price})
        return Response(rows, headers={"X-Price-Feed-Complete": str(complete).lower()})
