"""Participant savings estimates. Only the statistics layer sees own-system data."""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers

from allocation.errors import AllocationError
from allocation.read_model import CONSUMPTION_METER_TYPES
from allocation.validity import DateWindow, civil_date, day_length, period_window
from invoices.engine import DynamicTariffError, months_between
from invoices.replay import MissingRate, consumption_replay
from tariffs.models import BillingMode
from allocation.validity import active_during
from tariffs.reference.profiles import ANNUAL_KWH
from zev import access
from zev.models import AllocationMode, MeteringPointAssignment, Participant, Zev

from .models import READING_DURATIONS, ReadingResolution
from .participant_sites import add_personal_meters
from .savings_prices import price_option, savings_prices
from .supplementary.permissions import feature_enabled
from .supplementary.stats import gross_energy

CENT = Decimal("0.01")
ZERO = Decimal("0")


class SavingsRange(serializers.Serializer):
    zev_id = serializers.UUIDField()
    date_from = serializers.DateField()
    date_to = serializers.DateField()

    def validate(self, attrs):
        start, end = attrs["date_from"], attrs["date_to"]
        if not 0 <= (end - start).days < 366:
            raise serializers.ValidationError({"date_to": "Select a valid range of up to 366 days."})
        try:
            period_window(start, end)
        except OverflowError:
            raise serializers.ValidationError({"date_to": "Date range outside supported bounds."}) from None
        return attrs


class SavingsParams(SavingsRange):
    participant_id = serializers.UUIDField()
    grid_chf_per_kwh = serializers.DecimalField(max_digits=7, decimal_places=5, min_value=ZERO, required=False)
    reference = serializers.ChoiceField(choices=list(ANNUAL_KWH), required=False)
    extra_local_pct = serializers.IntegerField(min_value=0, max_value=100, default=20)

    def validate(self, attrs):
        if ("reference" in attrs) == ("grid_chf_per_kwh" in attrs):
            raise serializers.ValidationError("Choose one reference or enter a price.")
        return super().validate(attrs)


class SavingsMeterSerializer(serializers.Serializer):
    meter_id = serializers.CharField()
    location = serializers.CharField(allow_blank=True)


class SavingsParticipantSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    valid_from = serializers.DateField()
    meters = SavingsMeterSerializer(many=True)


class SavingsPriceSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    chf_per_kwh = serializers.CharField()


class SavingsReferenceSerializer(serializers.Serializer):
    source = serializers.CharField()
    annual_kwh = serializers.IntegerField()
    prices = SavingsPriceSerializer(many=True)


class SavingsOptionsSerializer(serializers.Serializer):
    participants = SavingsParticipantSerializer(many=True)
    references = SavingsReferenceSerializer(many=True)


def savings_options(user, *, zev_id, date_from, date_to):
    zev = get_object_or_404(Zev, pk=zev_id, disabled_at__isnull=True)
    participants = Participant.objects.filter(access.live_participant_q(), zev=zev)
    managed = access.can_manage(user, zev)
    if not managed:
        participants = participants.filter(user=user)
    by_id = {
        p.pk: {"id": p.pk, "name": p.display_name, "valid_from": p.valid_from, "meters": []}
        for p in participants.select_related("party")
    }
    if not managed and not by_id:
        raise Http404
    add_personal_meters(
        by_id, date_from, date_to, metering_point__zev=zev, metering_point__meter_type__in=CONSUMPTION_METER_TYPES,
    )
    choices = sorted(by_id.values(), key=lambda p: (p["name"].casefold(), p["valid_from"]))
    prices = savings_prices(zev, date_from, date_to)
    return {"participants": choices, "references": [price_option(key, rates) for key, rates in prices.items()]}


class SavingsScenarioSerializer(serializers.Serializer):
    total_chf = serializers.FloatField()
    grid_kwh = serializers.FloatField()
    local_kwh = serializers.FloatField()
    delta_chf = serializers.FloatField()
    delta_grid_kwh = serializers.FloatField()


class SavingsScenariosSerializer(serializers.Serializer):
    baseline = SavingsScenarioSerializer()
    without_zev = SavingsScenarioSerializer()
    more_local = SavingsScenarioSerializer(allow_null=True)


class SolarSavingsSerializer(serializers.Serializer):
    self_kwh = serializers.FloatField()
    value_chf = serializers.FloatField()


class MonthlySolarSavingsSerializer(serializers.Serializer):
    self_kwh = serializers.FloatField(allow_null=True)
    value_chf = serializers.FloatField(allow_null=True)
    reason = serializers.ChoiceField(choices=["low_coverage", "no_data"], allow_null=True)
    coverage_pct = serializers.FloatField(allow_null=True)
    start = serializers.DateField(allow_null=True)
    end = serializers.DateField(allow_null=True)


class SavingsMonthSerializer(serializers.Serializer):
    month = serializers.DateField()
    incomplete = serializers.BooleanField()
    scenarios = SavingsScenariosSerializer(allow_null=True)
    solar = MonthlySolarSavingsSerializer(allow_null=True)


class SavingsEstimateSerializer(serializers.Serializer):
    unavailable = serializers.ChoiceField(choices=["no_readings", "allocation", "tariff", "privacy"], allow_null=True)
    missing_month = serializers.DateField(required=False)
    reference = SavingsReferenceSerializer(required=False)
    includes_shared = serializers.BooleanField(required=False)
    behind_meter = serializers.BooleanField(required=False)
    minimum_pct = serializers.FloatField(required=False)
    totals = SavingsScenariosSerializer(required=False)
    solar = SolarSavingsSerializer(required=False, allow_null=True)
    months = SavingsMonthSerializer(many=True, required=False)


def _scenario(cost, grid, local, baseline):
    return {
        "total_chf": cost,
        "grid_kwh": grid,
        "local_kwh": local,
        "delta_chf": cost - baseline.total_chf,
        "delta_grid_kwh": grid - baseline.total_grid_kwh,
    }


def _purchases(totals, baseline):
    return _scenario(totals.total_chf, totals.total_grid_kwh, totals.total_local_kwh, baseline)


def _flat_cost(kwh, price):
    return (kwh * price).quantize(CENT, rounding=ROUND_HALF_UP)


def _solar(participant, start, end, price, enabled):
    gross = gross_energy([participant.pk], *period_window(start, end)) if enabled else None
    reason = gross["rates_withheld_reason"] if gross else "no_data"
    measured = None if reason else Decimal(str(gross["self_consumption_kwh"]))
    return {
        "reason": reason,
        "coverage_pct": gross["coverage_pct"] if gross else None,
        "start": civil_date(gross["covered_from"]) if gross else None,
        "end": civil_date(gross["covered_to"] - timedelta(microseconds=1)) if gross else None,
        "self_kwh": measured,
        "value_chf": _flat_cost(measured, price) if measured is not None else None,
    }


def _solar_total(months):
    rows = [month["solar"] for month in months if month["solar"]]
    if not rows or any(row["reason"] for row in rows):
        return None
    return {
        "self_kwh": sum(row["self_kwh"] for row in rows),
        "value_chf": sum(row["value_chf"] for row in rows),
    }


def _sum_scenarios(months):
    """Sum displayed amounts. Never add up just the successful months of a scenario."""
    totals = {}
    for key in ("baseline", "without_zev", "more_local"):
        rows = [m["scenarios"][key] for m in months if m["scenarios"]]
        totals[key] = (
            {field: sum(row[field] for row in rows) for field in rows[0]}
            if rows and all(rows) else None
        )
    return totals


def replay_participant(user, zev_id, participant_id, *, managed=False):
    """A live participation in the selected community. Personal access never inherits a grant."""
    if not getattr(user, "is_authenticated", False) or not user.is_active or user.pk is None:
        raise Http404
    participants = Participant.objects.select_related("zev").filter(
        access.live_participant_q(), zev_id=zev_id, zev__disabled_at__isnull=True,
    )
    if managed:
        if not access.can_manage(user, zev_id):
            raise Http404
    else:
        participants = participants.filter(user=user)
    return get_object_or_404(participants, pk=participant_id)


def simulate_savings(user, *, zev_id, participant_id, date_from, date_to, extra_local_pct,
                     grid_chf_per_kwh=None, reference=None, managed=False):
    participant = replay_participant(user, zev_id, participant_id, managed=managed)
    if not managed and active_during(
        participant.zev.tariffs.filter(billing_mode=BillingMode.SUPPLY_DEMAND), date_from, date_to,
    ).exists():
        return {"unavailable": "privacy"}
    if reference:
        prices = savings_prices(participant.zev, date_from, date_to).get(reference)
        if not prices:
            raise serializers.ValidationError({"reference": "Reference unavailable for this period."})
    else:
        prices = {year: grid_chf_per_kwh for year in range(date_from.year, date_to.year + 1)}
    try:
        result = _simulate(participant, date_from, date_to, prices, extra_local_pct, personal=not managed)
        if reference and not result["unavailable"]:
            result["reference"] = price_option(reference, prices)
        return result
    except (DynamicTariffError, MissingRate) as exc:
        if getattr(exc, "code", "").startswith("supply_demand_"):
            return {"unavailable": "allocation"}
        return {"unavailable": "tariff"}
    except AllocationError:
        return {"unavailable": "allocation"}


def consumption_meter_counts(participant, start, end):
    """Expected consumption meters by civil day, including allocated common meters."""
    assignments = MeteringPointAssignment.objects.filter(
        Q(participant=participant, allocation_mode=AllocationMode.PERSONAL) | Q(allocation_mode=AllocationMode.COMMUNITY),
        metering_point__zev=participant.zev, metering_point__meter_type__in=CONSUMPTION_METER_TYPES,
    ).active_during(start, end).values_list("valid_from", "valid_to", "allocation_mode")
    counts = Counter()
    for first, last, mode in assignments:
        if mode == AllocationMode.COMMUNITY:
            first = max(first, participant.valid_from)
            last = min(last or end, participant.valid_to or end)
        counts.update(DateWindow(max(start, first), min(last or end, end)).days())
    return counts


def _incomplete(readings, meters, start, end, covered_days):
    if not readings:
        return True
    # Billing rejects mixed resolutions. Compare per day so a second meter cannot hide missing days.
    resolution = readings[0].reading_resolution
    actual = Counter(row.day for row in readings)
    for day in DateWindow(start, end).days():
        slots = 1
        if resolution != ReadingResolution.DAILY:
            slots = day_length(day) // READING_DURATIONS[resolution]
        if not meters[day] or (day not in covered_days and actual[day] < slots * meters[day]):
            return True
    return False


def personal_solar_assignments(participant, start, end):
    return MeteringPointAssignment.objects.filter(
        participant=participant, allocation_mode=AllocationMode.PERSONAL,
        metering_point__has_behind_meter_generation=True,
    ).active_during(start, end)


def _simulate(participant: Participant, start: date, end: date, prices, extra: int, *, personal: bool):
    replay = consumption_replay(participant, start, end)
    if not replay:
        return {"unavailable": "no_readings"}

    meters = consumption_meter_counts(participant, start, end)
    solar_windows = list(
        personal_solar_assignments(participant, start, end).values_list("valid_from", "valid_to")
    ) if personal else []
    enabled = bool(solar_windows) and feature_enabled()
    months = []
    shared = False
    for month, lo, hi in months_between(start, end):
        price = prices[month.year]
        purchases = replay.get(month)
        scenarios = None
        readings = purchases.readings if purchases else []
        if purchases:
            shared |= any(row.community_share is not None for row in readings)
            try:
                baseline = purchases.price().totals
            except (MissingRate, DynamicTariffError):
                return {"unavailable": "tariff", "missing_month": month}
            try:
                alternative = purchases.price(extra).totals if extra else baseline
                more_local = _purchases(alternative, baseline)
            except (MissingRate, DynamicTariffError):
                more_local = None

            draw = baseline.total_grid_kwh + baseline.total_local_kwh
            scenarios = {
                "baseline": _purchases(baseline, baseline),
                "without_zev": _scenario(_flat_cost(draw, price), draw, ZERO, baseline),
                "more_local": more_local,
            }

        # Solar history has its own time window. Never add it to official purchases.
        solar = None
        if any(first <= hi and (last is None or last >= lo) for first, last in solar_windows):
            solar = _solar(participant, lo, hi, price, enabled)
        months.append({
            "month": month, "incomplete": _incomplete(readings, meters, lo, hi, purchases.covered_days if purchases else ()),
            "scenarios": scenarios, "solar": solar,
        })

    return {
        "unavailable": None,
        "includes_shared": shared,
        "behind_meter": bool(solar_windows),
        "minimum_pct": settings.SUPPLEMENTARY_MIN_COVERAGE * 100,
        "totals": _sum_scenarios(months),
        "solar": _solar_total(months),
        "months": months,
    }
