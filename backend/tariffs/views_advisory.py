"""Tariff read scope only. PDF rendering and issuance never call this endpoint."""
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasZevAccess
from zev import access
from zev.models import VatMode, Zev
from .advisory import advisory
from .errors import TariffErrorResponseMixin, TariffErrorResponseSerializer, TariffValidationMixin


class AdvisoryQuerySerializer(TariffValidationMixin, serializers.Serializer):
    zev_id = serializers.UUIDField()
    as_of = serializers.DateField(required=False, default=timezone.localdate, help_text="Defaults to today in Europe/Zurich.")


class AdvisoryProfileSerializer(serializers.Serializer):
    code = serializers.CharField()
    annual_kwh = serializers.IntegerField()
    total_net_rp = serializers.CharField()
    meter_net_rp = serializers.CharField()
    annual_net_chf = serializers.CharField()
    variable_net_rp = serializers.CharField()
    variable_rp = serializers.CharField(allow_null=True)
    total_rp = serializers.CharField(allow_null=True)
    example_rp = serializers.CharField(allow_null=True)
    local_percent = serializers.CharField(allow_null=True)
    grid_difference_rp = serializers.CharField(allow_null=True)
    review = serializers.ChoiceField(
        choices=[("total", "Above the full profile"), ("example", "Above 80% of the full profile"),
                 ("variable", "Above the variable price only")],
        allow_null=True, help_text="First matching check in order, at 0.001 Rp/kWh display precision.",
    )


class AdvisoryPricesSerializer(serializers.Serializer):
    grid_names = serializers.ListField(child=serializers.CharField())
    local_names = serializers.ListField(child=serializers.CharField())
    fixed_share = serializers.BooleanField()
    local_reviewable = serializers.BooleanField(help_text="A dated local outlier check is possible.")
    cap_percent = serializers.CharField(allow_null=True, help_text="Grid cap in percent, e.g. 80.")
    grid_base_rp = serializers.CharField(allow_null=True)
    grid_rp = serializers.CharField(allow_null=True, help_text="Final direct grid base without percentage add-ons.")
    local_base_rp = serializers.CharField(allow_null=True)
    local_rp = serializers.CharField(allow_null=True, help_text="Minimum final local rate on the chosen day.")
    local_high_rp = serializers.CharField(allow_null=True, help_text="Maximum final local rate on the chosen day.")


class ElcomAdvisorySerializer(serializers.Serializer):
    as_of = serializers.DateField()
    operator_id = serializers.IntegerField(allow_null=True)
    operator_name = serializers.CharField(allow_blank=True)
    municipality_id = serializers.IntegerField(allow_null=True)
    vat_mode = serializers.ChoiceField(choices=VatMode.choices)
    vat_percent = serializers.CharField(allow_null=True, help_text="Dated VAT in percent, e.g. 8.1.")
    status = serializers.ChoiceField(choices=[
        ("unavailable", "No unambiguous annual reference"), ("vat", "No unique VAT rate for this day"),
        ("missing", "Incomplete energy rates"), ("nonpositive", "Zero or negative rate"),
        ("varying", "Time bands or dynamic inputs"), ("changing", "Partial or changing year"),
        ("requires_allocation", "Requires community allocation"),
        ("metering", "Metering included per kWh"), ("ready", "Annual ratios available"),
    ])
    prices = AdvisoryPricesSerializer(allow_null=True)
    profiles = AdvisoryProfileSerializer(many=True)


class ElcomAdvisoryView(TariffErrorResponseMixin, APIView):
    permission_classes = [IsAuthenticated, HasZevAccess]

    @extend_schema(parameters=[AdvisoryQuerySerializer], responses={
        200: OpenApiResponse(ElcomAdvisorySerializer, "Dated comparison or reason it is unavailable."),
        400: OpenApiResponse(TariffErrorResponseSerializer, "Invalid date or community ID."),
        401: OpenApiResponse(TariffErrorResponseSerializer, "Authentication required."),
        403: OpenApiResponse(TariffErrorResponseSerializer, "No community read access."),
        404: OpenApiResponse(TariffErrorResponseSerializer, "Community missing or inaccessible."),
    })
    def get(self, request):
        """Compare a Swiss day's per-kWh prices with offline annual standard profiles.

        Decimal strings use Rp/kWh unless marked CHF or percent. Compare the
        final local price with the profile including VAT. An unavailable or
        partial comparison still returns 200 and never affects document issue.
        """
        query = AdvisoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = query.validated_data
        zev = Zev.objects.filter(pk=data["zev_id"]).first()
        if zev is None or not access.can_view(request.user, zev):
            raise NotFound()
        return Response(ElcomAdvisorySerializer(advisory(zev, data["as_of"])).data)
