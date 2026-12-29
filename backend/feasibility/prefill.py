"""Best-effort feasibility inputs from a ZEV's readings and active tariffs.

Participant energy uses all assigned-meter history, extrapolated to 365 days.
Participants with neither eligible production nor consumption use default
consumption. Self-consumption is measured per timestamp across all ZEV meters.

Retail includes grid energy, fees and levies. Only energy tariffs contribute
to local and feed-in prices.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Max, Min, Q, Sum
from django.db.models.functions import Least, TruncDate

from allocation.read_model import CONSUMPTION_METER_TYPES, METER_DIRECTION_Q, PRODUCTION_METER_TYPES
from allocation.validity import active_on, business_tz
from metering.analysis_inputs import DailyIntervals, IncompatibleIntervals, reading_snapshot
from metering.models import READING_DURATIONS, MeterReading, ReadingDirection
from tariffs.display_pricing import fixed_share_summary
from tariffs.dynamic.pricing import summarize_requests
from tariffs.models import BillingMode, EnergyType, FeedInRole, TariffCategory
from tariffs.periods import average_percentage
from tariffs.pricing import invoice_vat_rate, with_input_vat
from zev.models import MeteringPointAssignment, Participant, VatMode, Zev

from . import defaults

FOUR_PLACES = Decimal("0.0001")
FIVE_PLACES = Decimal("0.00001")


@dataclass(frozen=True)
class ParticipantPrefill:
    name: str
    annual_production_kwh: Decimal
    annual_consumption_kwh: Decimal
    has_metering_data: bool


@dataclass(frozen=True)
class FeasibilityPrefill:
    participants: list[ParticipantPrefill]
    self_consumption_rate: Decimal | None
    retail_price_chf_per_kwh: Decimal | None
    feed_in_price_chf_per_kwh: Decimal | None
    internal_energy_price_chf_per_kwh: Decimal | None


def _grid_vat_rate(zev: Zev, today: dt.date) -> Decimal:
    """Use today's invoice VAT rate for VAT-inclusive grid prices."""
    return invoice_vat_rate(today) if zev.vat_mode == VatMode.INCLUSIVE else Decimal("0")


def _energy_price_sum(
    zev: Zev, *, energy_type: str, today: dt.date, grid_base: Decimal | None = None,
) -> Decimal | None:
    """Estimate the grid base, local energy or feed-in price.

    Average only priced intervals. If a required price is missing, withhold the whole sum.
    """
    qs = active_on(zev.tariffs.filter(energy_type=energy_type), today)
    if energy_type == EnergyType.GRID:
        qs = qs.filter(billing_mode=BillingMode.ENERGY)
    else:
        qs = qs.filter(
            category=TariffCategory.ENERGY,
            billing_mode__in=[BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY],
        )

    tariffs = qs.prefetch_related("periods")
    summaries = summarize_requests({t.pk: (t, today) for t in tariffs if t.dynamic_source_id})
    vat_rate = _grid_vat_rate(zev, today) if energy_type == EnergyType.GRID else Decimal("0")
    has_add_on = energy_type == EnergyType.FEED_IN and any(t.feed_in_role == FeedInRole.ADD_ON for t in tariffs)
    total = Decimal("0")
    found = False
    for tariff in tariffs:
        bands = tariff.periods.all()
        if tariff.dynamic_source_id:
            price = summaries[tariff.pk].average_chf_per_kwh
            if price is None:
                return None
        elif not bands:
            # A supplement alone cannot stand in for an unpriced feed-in base.
            if has_add_on and tariff.is_feed_in_base():
                return None
            continue
        elif tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
            # A positive band can round to a 0.00% annual average.
            if grid_base is None and any(band.percentage for band in bands):
                return None
            price = (grid_base or Decimal("0")) * average_percentage(tariff) / Decimal("100")
        else:
            # Use the first band in model order for the static HT/NT approximation.
            price = bands[0].price_chf_per_kwh
        total += with_input_vat(tariff, price, vat_rate)
        found = True
    if not found:
        return None
    return total if energy_type == EnergyType.GRID else total.quantize(FIVE_PLACES)


def _all_in_retail_price(zev: Zev, today: dt.date, base: Decimal | None) -> Decimal | None:
    """Apply grid percentages to the same unrounded base used for local and feed-in prices."""
    if base is None:
        return None
    tariffs = active_on(
        zev.tariffs.filter(energy_type=EnergyType.GRID, billing_mode=BillingMode.PERCENTAGE_OF_ENERGY),
        today,
    ).prefetch_related("periods")
    total_pct = sum((average_percentage(tariff) for tariff in tariffs), Decimal("0"))
    return (base * (1 + total_pct / Decimal("100"))).quantize(FIVE_PLACES)


def _internal_energy_price(zev: Zev, today: dt.date, grid_base: Decimal | None = None) -> Decimal | None:
    """Use the complete daily mean for fixed shares. Exclude local fees."""
    fixed = active_on(zev.tariffs.filter(billing_mode=BillingMode.FIXED_SHARE), today).first()
    if fixed:
        price = fixed_share_summary(fixed, today)["price_chf_per_kwh"]
        return Decimal(price) if price is not None else None

    return _energy_price_sum(zev, energy_type=EnergyType.LOCAL, today=today, grid_base=grid_base)


def _reading_summaries_by_participant(participants: list[Participant]) -> dict:
    """Map participant IDs to meter/direction summaries.

    Each summary has direction, metering_point__meter_type, total, first and last.
    """
    # Ignore window ordering so DISTINCT means one participant/meter pair.
    bindings = list(
        MeteringPointAssignment.objects.filter(participant__in=participants)
        .order_by().values_list("participant_id", "metering_point_id").distinct()
    )
    by_meter = defaultdict(list)
    for row in (
        MeterReading.objects.filter(metering_point_id__in={mp_id for _, mp_id in bindings})
        .values("metering_point_id", "metering_point__meter_type", "direction")
        .annotate(total=Sum("energy_kwh"), first=Min("timestamp"), last=Max("timestamp"))
        .order_by()
    ):
        by_meter[row["metering_point_id"]].append(row)
    by_participant = defaultdict(list)
    for participant_id, mp_id in bindings:
        by_participant[participant_id].extend(by_meter[mp_id])
    return by_participant


def _extrapolated_annual_kwh(
    summaries, *, meter_types: list[str], direction: str
) -> tuple[Decimal, bool]:
    """Return (annual_kwh, found) from the combined eligible meter histories.

    ``found`` means the eligible readings have a positive total.
    """
    rows = [
        row for row in summaries
        if row["direction"] == direction and row["metering_point__meter_type"] in meter_types
    ]
    total = sum((row["total"] for row in rows), Decimal("0"))
    if total <= 0:
        return Decimal("0"), False

    first = min(row["first"] for row in rows)
    last = max(row["last"] for row in rows)
    span_days = max((last - first).days, 1)
    return total * Decimal(365) / Decimal(span_days), True


@reading_snapshot()
def _measured_self_consumption_rate(zev: Zev) -> Decimal | None:
    """Return Σ min(production_ts, consumption_ts) / Σ production_ts.

    Use all available history, including unassigned meters. The annual
    estimates remain usable even when intervals cannot be matched.
    """
    readings = MeterReading.objects.filter(METER_DIRECTION_Q, metering_point__zev=zev)
    totals = (
        readings.values("timestamp")
        .annotate(
            minimum=Min("energy_kwh"),
            first_resolution=Min("resolution"), last_resolution=Max("resolution"),
            produced=Sum("energy_kwh", filter=Q(direction=ReadingDirection.OUT), default=Decimal("0")),
            consumed=Sum("energy_kwh", filter=Q(direction=ReadingDirection.IN), default=Decimal("0")),
        )
        .order_by()
        .aggregate(
            total_produced=Sum("produced"), total_consumed=Sum("consumed"),
            self_consumed=Sum(Least("produced", "consumed")),
            min_reading=Min("minimum"),
            min_resolution=Min("first_resolution"), max_resolution=Max("last_resolution"),
        )
    )
    if totals["min_reading"] is None or totals["min_reading"] < 0:
        return None
    # Daily sums cannot establish that production and consumption coincided.
    if totals["min_resolution"] not in READING_DURATIONS:
        return None
    if totals["min_resolution"] != totals["max_resolution"]:
        # Only histories with several intervals need a check at Swiss midnight.
        days = readings.annotate(day=TruncDate("timestamp", tzinfo=business_tz())).order_by()
        intervals = DailyIntervals()
        try:
            for day, resolution in days.values_list("day", "resolution").distinct():
                if resolution not in READING_DURATIONS:
                    return None
                intervals.add(day, resolution)
        except IncompatibleIntervals:
            return None
    if totals["total_produced"] <= 0 or totals["total_consumed"] <= 0:
        return None

    return (totals["self_consumed"] / totals["total_produced"]).quantize(FOUR_PLACES)


def build_prefill(zev: Zev) -> FeasibilityPrefill:
    today = dt.date.today()

    active_participants = list(zev.participants.active_on(today))
    summaries = _reading_summaries_by_participant(active_participants)

    participants = []
    for participant in active_participants:
        production, has_production_data = _extrapolated_annual_kwh(
            summaries.get(participant.pk, ()),
            meter_types=PRODUCTION_METER_TYPES,
            direction=ReadingDirection.OUT,
        )
        consumption, has_consumption_data = _extrapolated_annual_kwh(
            summaries.get(participant.pk, ()),
            meter_types=CONSUMPTION_METER_TYPES,
            direction=ReadingDirection.IN,
        )
        has_data = has_production_data or has_consumption_data
        if not has_data:
            consumption = defaults.DEFAULT_PARTICIPANT_CONSUMPTION_KWH

        participants.append(
            ParticipantPrefill(
                name=participant.full_name,
                annual_production_kwh=production,
                annual_consumption_kwh=consumption,
                has_metering_data=has_data,
            )
        )

    grid_base = _energy_price_sum(zev, energy_type=EnergyType.GRID, today=today)
    return FeasibilityPrefill(
        participants=participants,
        self_consumption_rate=_measured_self_consumption_rate(zev),
        retail_price_chf_per_kwh=_all_in_retail_price(zev, today, grid_base),
        feed_in_price_chf_per_kwh=_energy_price_sum(
            zev, energy_type=EnergyType.FEED_IN, today=today, grid_base=grid_base
        ),
        internal_energy_price_chf_per_kwh=_internal_energy_price(zev, today, grid_base),
    )
