"""
Invoice calculation engine for OpenZEV.

Algorithm:
1. Collect participant IN readings and participant OUT production readings in period.
2. For each timestamp, compute ZEV total consumption and production.
3. Allocate local energy per timestamp (not only per-period) using participant share of that timestamp.
4. Price local/grid energy consumption and producer compensation per timestamp (HT/NT aware).
5. Build invoice totals and line items.
"""
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from typing import Iterable, NamedTuple
from uuid import UUID

from django.db import connection, models, transaction
from django.db.models.functions import Cast
from django.utils import timezone

from billiard.exceptions import SoftTimeLimitExceeded

from allocation.errors import AllocationError
from allocation.read_model import (
    CONSUMPTION,
    CONSUMPTION_METER_TYPES,
    PRODUCTION,
    PRODUCTION_METER_TYPES,
    community_allocation_readings,
    community_totals_by_timestamp,
    iter_allocated_readings,
)
from allocation.validity import (
    active_during,
    civil_date,
    period_end_exclusive_dt,
    period_start_dt,
    period_window,
    wall_clock,
)
from allocation.split import split_consumption, split_production
from allocation.windows import AssignmentWindows
from zev.models import AllocationMode, Zev, Participant, MeteringPoint, MeteringPointAssignment, VatMode
from tariffs.dynamic.evidence import fetch_sources, record_invoice_evidence
from tariffs.models import BillingMode, EnergyType, FeedInPricingMode, SplitKey, Tariff, TariffCategory, TariffPeriod
from tariffs.periods import resolve_band
from tariffs.pricing import (
    DynamicSeries,
    OverlappingPriceIntervals,
    QuarterlyRmpMissing,
    bears_input_vat,
    floored,
    invoice_vat_rate,
    is_active,
    is_active_during,
    percentage_base,
    price_at,
    with_input_vat,
)
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from .band_labels import band_description, translations_for as band_translations_for
from .document_parties import build_issuer, build_recipient
from .charges import CHARGE_SORT_ORDER, ChargeLine, charge_lines_by_participant, pass_through_total
from .models import Invoice, InvoiceItem, InvoiceStatus
from .payment_reference import create_invoice_with_reference
from .overlap import first_replacement_blocker, load_overlaps
from .rounding import rounding_difference, rounding_step
from .workflow import apply_open_credits
from metering.locks import lock_billing_inputs
from .reading_impact import settle_regeneration

logger = logging.getLogger(__name__)


# ─── Allocation ───────────────────────────────────────────────────────────────
#
# How the community's solar output is divided between its members at a single
# timestamp lives in ``allocation.split`` (ADR 0013); the imports above keep
# existing importers working.


# ─── Gathering ────────────────────────────────────────────────────────────────


ParticipantWeightWindow = tuple[date, date | None, Decimal]


@dataclass
class InvoiceGenerationContext:
    """Community-wide denominators shared by one ZEV-period batch."""

    scope: tuple[UUID, date, date]
    weight_windows: list[ParticipantWeightWindow]
    weight_sum_by_date: dict[date, Decimal]
    weight_sums_by_tariff: dict[UUID, dict[date, Decimal]] = field(default_factory=dict)
    participant_counts_by_tariff: dict[UUID, dict[date, int]] = field(default_factory=dict)
    # The issuer block copied onto every invoice of the batch (#761): the
    # issuer on the period's last day, built once.
    _issuer: dict | None = field(default=None, repr=False)
    # Every charge dated in the period, as each participant's lines; built on
    # first use and shared by the whole batch (#924).
    _charge_lines: "dict[UUID, list[ChargeLine]] | None" = field(default=None, repr=False)
    # Valid only while the current invoice holds the source locks.
    _dynamic_series_cache: "dict[UUID, DynamicSeries]" = field(default_factory=dict, repr=False)
    # One community-wide reading scan per premium window, not one per participant.
    _coarse_readings_by_window: dict[tuple[datetime, datetime], bool] = field(default_factory=dict, repr=False)

    def issuer(self, zev: Zev) -> dict:
        if self._issuer is None:
            self._issuer = build_issuer(zev, self.scope[2])
        return self._issuer

    def charge_lines(self, zev: Zev, participant_id: UUID) -> list[ChargeLine]:
        if self._charge_lines is None:
            _zev_id, period_start, period_end = self.scope
            self._charge_lines = charge_lines_by_participant(zev, period_start, period_end)
        return self._charge_lines.get(participant_id, [])

    def dynamic_series(self, source_id: UUID) -> DynamicSeries:
        series = self._dynamic_series_cache.get(source_id)
        if series is None:
            _zev_id, period_start, period_end = self.scope
            start, end = period_window(period_start, period_end)
            series = self._dynamic_series_cache[source_id] = DynamicSeries.load(
                source_id, start=start, end=end
            )
        return series

    def coarse_allocation_readings(self, start: datetime, end: datetime) -> bool:
        window = (start, end)
        if window not in self._coarse_readings_by_window:
            self._coarse_readings_by_window[window] = _coarse_allocation_readings_exist(self.scope[0], start, end)
        return self._coarse_readings_by_window[window]

    @classmethod
    def build(
        cls,
        zev: Zev,
        period_start: date,
        period_end: date,
        *,
        windows: list[ParticipantWeightWindow] | None = None,
    ) -> "InvoiceGenerationContext":
        if windows is None:
            windows = _participant_weight_windows(zev, period_start, period_end)
        return cls(
            scope=(zev.pk, period_start, period_end),
            weight_windows=windows,
            weight_sum_by_date=_allocation_weight_sum_by_date(
                zev, period_start, period_end, windows=windows,
            ),
        )

    def validate_for(
        self, participant: Participant, period_start: date, period_end: date,
    ) -> None:
        if self.scope != (participant.zev_id, period_start, period_end):
            raise ValueError("Invoice generation context does not match invoice scope.")


class PeriodReadings(NamedTuple):
    """Everything the pricing loops need to read, fetched once per invoice.

    The two ``*_by_ts`` maps are community-wide totals per timestamp; the four
    querysets are the individual participant's own readings and the ZEV's
    community-allocated readings. ``assignment_windows`` is ZEV-wide (not
    participant-scoped) so it can resolve *any* window at a given timestamp —
    the participant's own, another participant's, or a community one — which
    is what lets the pricing loops tell a true gap apart from energy that
    simply belongs to somebody, or something, else (§7.3).

    ``weight_sum_by_date`` is the community's date-granular allocation-weight
    denominator for the invoice period, used to turn a community reading's
    price into this participant's share. There is deliberately no month-
    granular twin here: the fixed-fee denominators are clamped to each
    tariff's own validity and cached per tariff by ``InvoiceGenerationContext``.
    """

    participant_consumption: models.QuerySet
    participant_production: models.QuerySet
    community_consumption: models.QuerySet
    community_production: models.QuerySet
    zev_consumption_by_ts: dict
    zev_production_by_ts: dict
    weight_sum_by_date: dict
    assignment_windows: AssignmentWindows


def _assigned_metering_points(zev, meter_types, period_start, period_end, participant=None, allocation_mode=None):
    """Metering points of ``meter_types`` assigned during the period.

    An assignment counts if it began on or before the period ended and had not
    already finished before it began. Passing ``participant`` narrows this to
    one member; omitting it covers the whole community. Passing
    ``allocation_mode`` narrows to metering points with at least one matching
    assignment in the period — the per-reading gate still decides whether a
    *specific* reading's window actually matches, since one meter's mode can
    change mid-period (§7.3).

    Bidirectional points appear in both the consumption and production sets,
    which is how a single meter can feed the pool and draw from it.
    """
    filters = {
        "zev": zev,
        "meter_type__in": meter_types,
    }
    if participant is not None:
        filters["assignments__participant"] = participant
    if allocation_mode is not None:
        filters["assignments__allocation_mode"] = allocation_mode
    # Overlap predicate on the assignments relation (not the row itself,
    # so active_during() does not apply).
    filters["assignments__valid_from__lte"] = period_end
    return MeteringPoint.objects.filter(**filters).filter(
        models.Q(assignments__valid_to__isnull=True)
        | models.Q(assignments__valid_to__gte=period_start)
    ).distinct()


def _readings_in_period(metering_points, start_dt, end_dt, direction):
    return MeterReading.objects.filter(
        metering_point__in=metering_points,
        timestamp__gte=start_dt,
        timestamp__lt=end_dt,
        direction=direction,
    )


def _reading_rows(readings: models.QuerySet, assignment_windows: AssignmentWindows):
    """Stream billing fields without instantiating readings.

    Cache assignments by meter and Swiss date. Cast UUIDs to text to avoid
    driver conversion on each row.
    """
    assignments: dict[tuple[str, date], object] = {}
    day_end = None
    for reading_id, ts, point, energy_kwh, reading_resolution in readings.order_by("timestamp").values_list(
        Cast("id", models.TextField()), "timestamp",
        Cast("metering_point_id", models.TextField()), "energy_kwh", "resolution",
    ).iterator():
        if day_end is None or ts >= day_end:  # oldest first: a new civil day starts here
            day = civil_date(ts)
            day_end = period_end_exclusive_dt(day)
        try:
            assignment = assignments[point, day]
        except KeyError:
            assignment = assignments[point, day] = assignment_windows.assignment_at(UUID(point), ts)
        yield reading_id, ts, day, assignment, energy_kwh, reading_resolution


def _gather_period_readings(
    participant,
    period_start,
    period_end,
    generation_context: InvoiceGenerationContext,
) -> PeriodReadings:
    """Fetch the participant's own readings and the community-wide totals."""
    zev = participant.zev
    start_dt, end_dt = period_window(period_start, period_end)

    def own_points(meter_types):
        return _assigned_metering_points(
            zev, meter_types, period_start, period_end,
            participant=participant,
        )

    def community_points(meter_types):
        return _assigned_metering_points(
            zev, meter_types, period_start, period_end,
            allocation_mode=AllocationMode.COMMUNITY,
        )

    # Physical community pool totals per timestamp — every metering point of
    # the ZEV regardless of assignment (ADR 0013): a never-assigned meter still
    # feeds the community pool, even though its readings are billed to nobody.
    zev_consumption_by_ts, zev_production_by_ts = community_totals_by_timestamp(
        zev, start_dt, end_dt
    )

    return PeriodReadings(
        participant_consumption=_readings_in_period(
            own_points(CONSUMPTION_METER_TYPES), start_dt, end_dt, ReadingDirection.IN),
        participant_production=_readings_in_period(
            own_points(PRODUCTION_METER_TYPES), start_dt, end_dt, ReadingDirection.OUT),
        community_consumption=_readings_in_period(
            community_points(CONSUMPTION_METER_TYPES), start_dt, end_dt, ReadingDirection.IN),
        community_production=_readings_in_period(
            community_points(PRODUCTION_METER_TYPES), start_dt, end_dt, ReadingDirection.OUT),
        zev_consumption_by_ts=zev_consumption_by_ts,
        zev_production_by_ts=zev_production_by_ts,
        weight_sum_by_date=generation_context.weight_sum_by_date,
        # ZEV-wide, not participant-scoped: the personal loops must be able to
        # resolve *any* window at a reading's timestamp — another
        # participant's, or a community one — to tell a true gap apart from
        # energy that simply belongs to somebody, or something, else (§7.3).
        assignment_windows=AssignmentWindows.for_zev(zev, period_start, period_end),
    )


class InvoiceNotReplaceableError(ValueError):
    """An overlapping invoice keeps the period from being generated."""

    code = "invoice_not_replaceable"

    def __init__(self, invoice, reason: str, message: str):
        self.invoice_number = invoice.invoice_number
        self.reason = reason
        super().__init__(message)

    def as_dict(self) -> dict:
        return {"code": self.code, "reason": self.reason, "invoice_number": self.invoice_number, "error": str(self)}


def _replaceable_overlapping_invoice_ids(participant, period_start, period_end):
    """Lock overlaps once, refusing issued states before pricing or replacement."""
    overlapping = load_overlaps(
        Invoice.objects.filter(participant=participant).order_by("pk").select_for_update(),
        period_start, period_end,
    )
    blocker = first_replacement_blocker(overlapping, period_start, period_end)
    if blocker is not None:
        invoice, reason = blocker
        if reason == "issued":
            message = f"Invoice {invoice.invoice_number} already has status '{invoice.status}' and cannot be regenerated."
        else:
            message = f"Replacement period must cover the whole period of invoice {invoice.invoice_number}."
        raise InvoiceNotReplaceableError(invoice, reason, message)
    return [invoice.id for invoice in overlapping if invoice.approved_at is None]


# ─── Pricing state ────────────────────────────────────────────────────────────


class DynamicTariffError(ValueError):
    """A tariff configuration cannot safely price an invoice."""

    code = "invalid_dynamic_tariff"
    #: The tariff's link to the source the error is about.
    source_field = "dynamic_source_id"

    def __init__(self, *, tariff: Tariff, message: str):
        self.tariff_id = tariff.pk
        self.tariff_name = tariff.name
        self.source_id = getattr(tariff, self.source_field)
        super().__init__(message)

    def as_dict(self) -> dict:
        return {
            "code": self.code, "error": str(self),
            "tariff_id": str(self.tariff_id), "tariff_name": self.tariff_name,
            "source_id": str(self.source_id),
        }


class DynamicPriceGapError(DynamicTariffError):
    """A missing price must abort billing, never silently price energy at zero."""

    code = "dynamic_price_gap"

    def __init__(self, *, tariff: Tariff, missing_at: datetime):
        self.missing_at = missing_at
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" has no dynamic price at {missing_at.isoformat()}: '
            "the fetched series does not cover this reading. Refresh the source, "
            "or wait for the gap to fill, before generating this invoice."
        ))

    def as_dict(self) -> dict:
        return {**super().as_dict(), "missing_at": self.missing_at.isoformat()}


class DynamicReadingIntervalError(DynamicTariffError):
    code = "dynamic_reading_interval_invalid"

    def __init__(self, *, tariff: Tariff, reading_at: datetime, reason: str):
        self.reading_at = reading_at
        self.reason = reason
        detail = {
            "unsupported_resolution": "Use a supported reading resolution.",
            "daily_start": "Daily readings must start at midnight Swiss time.",
            "outside_billing_window": "The reading extends past the invoice period or tariff validity.",
        }[reason]
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" cannot price the reading starting at {reading_at.isoformat()}. {detail}'
        ))

    def as_dict(self) -> dict:
        return {**super().as_dict(), "reading_at": self.reading_at.isoformat(), "reason": self.reason}


class DynamicReadingPriceChangeError(DynamicTariffError):
    code = "dynamic_reading_price_change"

    def __init__(self, *, tariff: Tariff, reading_at: datetime, price_changed_at: datetime):
        self.reading_at = reading_at
        self.price_changed_at = price_changed_at
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" changes price at {price_changed_at.isoformat()} within the reading '
            f"starting at {reading_at.isoformat()}. Import shorter readings aligned with price changes "
            "if available, or use a tariff compatible with the available readings."
        ))

    def as_dict(self) -> dict:
        return {
            **super().as_dict(), "reading_at": self.reading_at.isoformat(),
            "price_changed_at": self.price_changed_at.isoformat(),
        }


class DynamicPriceOverlapError(DynamicTariffError):
    code = "dynamic_price_overlap"

    def __init__(self, *, tariff: Tariff, source_id: UUID, overlap_at: datetime):
        self.overlap_at = overlap_at
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" has overlapping prices at {overlap_at.isoformat()}. '
            "Ask an administrator to review the price source."
        ))
        self.source_id = source_id

    def as_dict(self) -> dict:
        return {**super().as_dict(), "overlap_at": self.overlap_at.isoformat()}


def _load_tariff_series(tariff, load_series):
    def load(source_id):
        try:
            return load_series(source_id)
        except OverlappingPriceIntervals as exc:
            raise DynamicPriceOverlapError(
                tariff=tariff, source_id=source_id, overlap_at=exc.start,
            ) from exc

    return load(tariff.dynamic_source_id), load(tariff.rmp_source_id) if tariff.rmp_source_id else None


class QuarterlyRmpMissingError(DynamicTariffError):
    """A premium needs BFE's reference price for the whole quarter; never assume none."""

    code = "quarterly_rmp_missing"
    source_field = "rmp_source_id"

    def __init__(self, *, tariff: Tariff, missing_at: datetime):
        self.missing_at = missing_at
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" has no BFE reference price for the quarter containing '
            f"{missing_at.isoformat()}. Bill after BFE publishes it."
        ))

    def as_dict(self) -> dict:
        return {**super().as_dict(), "missing_at": self.missing_at.isoformat()}


def _validate_dynamic_tariff(tariff):
    errors = tariff._dynamic_source_errors() | tariff._feed_in_premium_errors()
    if errors:
        raise DynamicTariffError(
            tariff=tariff,
            message=" ".join(message for error in errors.values() for message in error.messages),
        )


def _coarse_allocation_readings_exist(zev_id, start: datetime, end: datetime) -> bool:
    return community_allocation_readings(zev_id, start, end).exclude(resolution=ReadingResolution.FIFTEEN_MIN).exists()


def _validate_dynamic_allocation_resolutions(tariffs, zev_id, start, end):
    if any(tariff.feed_in_pricing_mode != FeedInPricingMode.STATUTORY_PREMIUM for tariff in tariffs):
        readings = community_allocation_readings(zev_id, start, end)
        resolutions = readings.order_by().values_list("resolution", flat=True).distinct()[:2]
        if len(resolutions) > 1:
            raise AllocationError(
                "Mixed reading resolutions in the billing period. "
                "All consumption and production readings must use the same interval."
            )


def _validate_premium_meter_resolution(tariff, period_start, period_end, generation_context=None):
    if tariff.feed_in_pricing_mode != FeedInPricingMode.STATUTORY_PREMIUM:
        return
    window = period_window(max(period_start, tariff.valid_from), min(period_end, tariff.valid_to or period_end))
    coarse = (
        generation_context.coarse_allocation_readings(*window) if generation_context is not None
        else _coarse_allocation_readings_exist(tariff.zev_id, *window)
    )
    if coarse:
        raise DynamicTariffError(tariff=tariff, message=(
            f'"{tariff.name}": premium billing requires 15-minute readings.'
        ))


def _dynamic_price_at(tariff, ts, series, rmp_series=None) -> Decimal:
    try:
        price, _ = price_at(tariff, ts, series=series, rmp_series=rmp_series)
    except QuarterlyRmpMissing as exc:
        raise QuarterlyRmpMissingError(tariff=tariff, missing_at=ts) from exc
    if price is None:
        raise DynamicPriceGapError(tariff=tariff, missing_at=ts)
    return price


_READING_DURATIONS = {
    ReadingResolution.FIFTEEN_MIN: timedelta(minutes=15),
    ReadingResolution.HOURLY: timedelta(hours=1),
}


def _dynamic_price_for_reading(
    tariff: Tariff, ts: datetime, reading_resolution: str, series: DynamicSeries,
    rmp_series: DynamicSeries | None, billing_end: datetime,
) -> Decimal:
    if tariff.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM:
        return _dynamic_price_at(tariff, ts, series, rmp_series)

    duration = _READING_DURATIONS.get(reading_resolution)
    if duration is not None:
        end = ts + duration  # UTC instants, including across a DST transition
    elif reading_resolution == ReadingResolution.DAILY:
        day = civil_date(ts)
        if ts != period_start_dt(day):
            raise DynamicReadingIntervalError(tariff=tariff, reading_at=ts, reason="daily_start")
        end = period_end_exclusive_dt(day)
    else:
        raise DynamicReadingIntervalError(tariff=tariff, reading_at=ts, reason="unsupported_resolution")
    # The retained price evidence ends at the invoice or tariff boundary.
    if end > billing_end or (tariff.valid_to and end > period_end_exclusive_dt(tariff.valid_to)):
        raise DynamicReadingIntervalError(tariff=tariff, reading_at=ts, reason="outside_billing_window")

    covered_until = ts
    rate = None
    changed_at = None
    for start, stop, fetched_price in series.overlapping(ts, end):
        if start > covered_until:
            break
        effective_price = floored(tariff, fetched_price)
        if rate is None:
            rate = effective_price
        elif effective_price != rate and changed_at is None:
            changed_at = start
        covered_until = stop
        if covered_until >= end:
            if changed_at is not None:
                raise DynamicReadingPriceChangeError(tariff=tariff, reading_at=ts, price_changed_at=changed_at)
            return rate
    raise DynamicPriceGapError(tariff=tariff, missing_at=covered_until)


def _billable_energy_types_by_reading(zev, period_start, period_end):
    """Energy types the batch engine can price for each (timestamp, reading resolution)."""
    start, end = period_window(period_start, period_end)
    participant_rows = list(
        active_during(zev.participants, period_start, period_end)
        .values_list("id", "valid_from", "valid_to", "allocation_weight")
    )
    participant_ids = {participant_id for participant_id, *_rest in participant_rows}
    weight_sums = _allocation_weight_sum_by_date(
        zev,
        period_start,
        period_end,
        windows=[row[1:] for row in participant_rows],
    )
    windows = AssignmentWindows.for_zev(zev, period_start, period_end)
    consumption, production = community_totals_by_timestamp(zev, start, end)
    requirements: dict[tuple[datetime, str], set[str]] = {}

    for kind in (CONSUMPTION, PRODUCTION):
        readings = iter_allocated_readings(
            zev,
            start,
            end,
            kind=kind,
            windows=windows,
            consumption_by_ts=consumption,
            production_by_ts=production,
            with_split=False,
        )
        for reading in readings:
            day = civil_date(reading.timestamp)
            if reading.allocation_mode == AllocationMode.PERSONAL:
                if reading.holder_id not in participant_ids:
                    continue
            elif reading.allocation_mode == AllocationMode.COMMUNITY:
                if day not in weight_sums:
                    continue
            else:
                continue
            if reading.energy_kwh <= 0:
                continue

            required = requirements.setdefault((reading.timestamp, reading.reading_resolution), set())
            local_pool = min(reading.zev_consumption_kwh, reading.zev_production_kwh)
            if local_pool > 0:
                required.add(EnergyType.LOCAL)
            if kind == CONSUMPTION and reading.zev_consumption_kwh > reading.zev_production_kwh:
                required.add(EnergyType.GRID)
            elif kind == PRODUCTION and reading.zev_production_kwh > reading.zev_consumption_kwh:
                required.add(EnergyType.FEED_IN)

    return requirements


def preflight_dynamic_prices(zev, period_start, period_end):
    """Refuse known configuration/price-use failures before queueing a batch.

    Coverage is checked for the reading intervals the batch engine can actually price,
    matching single-invoice generation. Readiness remains the conservative
    full-window signal. The worker still validates under source locks because
    preflight cannot reserve prices while it waits in the queue.
    """
    tariffs = list(active_during(
        Tariff.objects.filter(zev=zev), period_start, period_end,
    ).select_related("dynamic_source", "rmp_source").prefetch_related("periods"))
    dynamic_tariffs = [tariff for tariff in tariffs if tariff.dynamic_source_id]
    for tariff in dynamic_tariffs:
        _validate_dynamic_tariff(tariff)
        _validate_premium_meter_resolution(tariff, period_start, period_end)
    if not dynamic_tariffs:
        return

    start, end = period_window(period_start, period_end)
    _validate_dynamic_allocation_resolutions(dynamic_tariffs, zev.pk, start, end)
    requirements = sorted(_billable_energy_types_by_reading(zev, period_start, period_end).items())
    percentage_tariffs = [
        tariff for tariff in tariffs
        if tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY
        and tariff.energy_type in {EnergyType.LOCAL, EnergyType.GRID}
        and len(tariff.periods.all()) > 0
    ]
    def _bills_nonzero_percentage_at(tariff, timestamp) -> bool:
        band = resolve_band(tariff.periods.all(), timestamp)
        return band is not None and bool(band.percentage)

    grid_base_required = {
        (timestamp, reading_resolution) for (timestamp, reading_resolution), energy_types in requirements
        if any(
            tariff.energy_type in energy_types
            and is_active(tariff, civil_date(timestamp))
            and _bills_nonzero_percentage_at(tariff, timestamp)
            for tariff in percentage_tariffs
        )
    }
    @lru_cache(maxsize=None)
    def load_series(source_id):
        return DynamicSeries.load(source_id, start=start, end=end)

    for tariff in dynamic_tariffs:
        series_pair = None
        for (timestamp, reading_resolution), energy_types in requirements:
            if not is_active(tariff, civil_date(timestamp)):
                continue
            directly_priced = tariff.energy_type in energy_types
            needed_for_base = (
                tariff.energy_type == EnergyType.GRID
                and (timestamp, reading_resolution) in grid_base_required
            )
            if directly_priced or needed_for_base:
                if series_pair is None:
                    series_pair = _load_tariff_series(tariff, load_series)
                series, rmp_series = series_pair
                _dynamic_price_for_reading(tariff, timestamp, reading_resolution, series, rmp_series, end)


class TariffResolver:
    """Answers "which tariffs apply on this day" without rescanning the list.

    The pricing loops ask that question once per reading, so the tariffs are
    bucketed by billing mode and energy type up front and the per-day validity
    filter is memoised. Only the two energy-priced modes are bucketed; fixed
    fees are handled separately and once, not per reading.
    """

    def __init__(
        self,
        tariffs: Iterable[Tariff],
        generation_context: "InvoiceGenerationContext | None" = None,
        *,
        input_vat_rate: Decimal = Decimal("0"),
    ):
        # Non-zero only for a ZEV on VatMode.INCLUSIVE: the grid prices a
        # percentage tariff is a share of are billed to participants with VAT
        # folded in, so the share is taken of that grossed price.
        self.input_vat_rate = input_vat_rate
        self._energy: dict[str, list[Tariff]] = {}
        self._percentage: dict[str, list[Tariff]] = {}
        for tariff in tariffs:
            if tariff.billing_mode == BillingMode.ENERGY:
                self._energy.setdefault(tariff.energy_type, []).append(tariff)
            elif tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY and len(tariff.periods.all()) > 0:
                self._percentage.setdefault(tariff.energy_type, []).append(tariff)
        self._active_cache: dict[tuple[str, str, date], list[Tariff]] = {}
        self._band_cache: dict[tuple[UUID, tuple], "TariffPeriod | None"] = {}
        # (energy_type, day) -> (its rates, whether a dynamic tariff takes part); days
        # with the same static tariffs in force share one dict (see ``rates``).
        self._rates_by_day: dict[tuple[str, date], tuple[dict, bool]] = {}
        self._rates_by_set: dict[tuple, dict] = {}
        self._context = generation_context
        self._billing_end = period_end_exclusive_dt(generation_context.scope[2]) if generation_context else None

    def _active(self, bucket: str, buckets: dict, energy_type: str, day: date) -> list[Tariff]:
        key = (bucket, energy_type, day)
        if key not in self._active_cache:
            self._active_cache[key] = [
                tariff for tariff in buckets.get(energy_type, []) if is_active(tariff, day)
            ]
        return self._active_cache[key]

    def _band(self, tariff: Tariff, ts: datetime) -> "TariffPeriod | None":
        """``tariffs.periods.resolve_band``, memoised on what the resolution reads.

        The pricing loops resolve a band for every reading, and band
        resolution depends only on the wall-clock month, weekday and time of
        day (``tariffs.periods.resolve_band``) — a handful of distinct values
        however many readings there are.
        """
        key = (tariff.pk, _band_key(ts))
        try:
            return self._band_cache[key]
        except KeyError:
            band = self._band_cache[key] = resolve_band(tariff.periods.all(), ts)
            return band

    def energy(self, energy_type: str, day: date) -> list[Tariff]:
        """Tariffs priced per kWh of ``energy_type`` and valid on ``day``."""
        return self._active("energy", self._energy, energy_type, day)

    def percentage(self, energy_type: str, day: date) -> list[Tariff]:
        """Tariffs charging a percentage of the grid rate, valid on ``day``."""
        return self._active("pct", self._percentage, energy_type, day)

    def price_at(
        self, tariff: Tariff, ts: datetime, *, reading_resolution: str,
    ) -> tuple[Decimal, "TariffPeriod | None"]:
        """The price at ``ts``, and the band that set it for a static tariff.

        Dynamic prices cover the whole reading. Dynamic tariffs have no band to itemise.
        """
        if tariff.dynamic_source_id:
            if self._context is None or self._billing_end is None:
                raise ValueError(
                    "TariffResolver needs a generation_context to price a dynamic tariff."
                )
            series, rmp_series = _load_tariff_series(tariff, self._context.dynamic_series)
            price = _dynamic_price_for_reading(
                tariff, ts, reading_resolution, series, rmp_series, self._billing_end,
            )
            return price, None
        return price_at(tariff, ts, band=self._band(tariff, ts))

    def rates(
        self, energy_type: str, ts: datetime, day: date, *, reading_resolution: str,
    ) -> tuple[tuple, tuple]:
        """Every per-kWh rate that prices ``energy_type`` at ``ts``, memoised.

        Returns ``(energy, percentage)``: ``(tariff, price, band)`` for each
        energy tariff and ``(tariff, effective_price, grid_base, band)`` for
        each percentage tariff that charges something at ``ts``. A rate does
        not depend on the quantity, so it is computed once per instant and
        reading resolution when a dynamic tariff takes part, otherwise per set
        of tariffs in force and band key (see ``_band``).
        """
        try:
            cache, dynamic = self._rates_by_day[energy_type, day]
        except KeyError:
            in_force = (
                tuple(self.energy(energy_type, day)),
                tuple(self.percentage(energy_type, day)),
                tuple(self.energy(EnergyType.GRID, day)),  # the percentage base
            )
            dynamic = any(tariff.dynamic_source_id for group in in_force for tariff in group)
            cache = {} if dynamic else self._rates_by_set.setdefault(in_force, {})
            self._rates_by_day[energy_type, day] = cache, dynamic
        key = (ts, reading_resolution) if dynamic else _band_key(ts)
        if key in cache:
            return cache[key]
        energy = tuple(
            (tariff, *self.price_at(tariff, ts, reading_resolution=reading_resolution))
            for tariff in self.energy(energy_type, day)
        )
        # A 0% band at ts produces nothing and does not resolve the grid base, so the
        # base is only computed once at least one band charges something at ts.
        pct_prices = []
        for tariff in self.percentage(energy_type, day):
            pct, period = self.percentage_at(tariff, ts)
            if pct:
                pct_prices.append((tariff, pct, period))
        percentage = []
        if pct_prices:
            # A dynamic grid tariff flows into the percentage base through the same
            # funnel a direct energy line uses, so a levy charged as a % of the grid
            # rate follows the fetched series.
            net_base = Decimal("0")
            gross_base = Decimal("0")
            for t in self.energy(EnergyType.GRID, day):
                price = self.price_at(t, ts, reading_resolution=reading_resolution)[0]
                net_base += price
                # The same classifier the engine grosses lines with, so the base is
                # exactly what a participant would otherwise be billed.
                gross_base += with_input_vat(t, price, self.input_vat_rate)
            # A percentage line that itself bears input VAT is grossed afterwards
            # in _build_item_payloads, so its base stays net here (grossing both
            # would apply the VAT twice). The usual line (local energy) is never
            # grossed, so it takes the grossed base. Credits (sign=-1) take the
            # same base, so a producer's credit and the charges still net to zero.
            for tariff, pct, period in pct_prices:
                grid_base = percentage_base(tariff, net_base, gross_base)
                percentage.append((tariff, grid_base * (pct / Decimal("100")), grid_base, period))
        rates = cache[key] = (energy, tuple(percentage))
        return rates

    def percentage_at(self, tariff: Tariff, ts: datetime) -> tuple[Decimal, "TariffPeriod | None"]:
        """The percentage-of-energy tariff's band percentage at ``ts``, and the band.

        Resolved through the same ``resolve_band`` memo as
        ``price_at`` — a percentage tariff is bucketed by band exactly like an
        energy tariff (§5.1), there is no separate rule for it. ``(0, None)``
        for a tariff with no band.
        """
        period = self._band(tariff, ts)
        return (period.percentage if period is not None else Decimal("0")), period


class ItemAccumulator:
    """Collects priced quantities per tariff until the invoice is written.

    One tariff can produce more than one invoice line: a participant with a
    bidirectional meter is charged for what they drew and credited for what
    they sold under the same tariff, which is what ``bucket`` separates.

    With ``itemize_bands`` the band that priced each reading splits the line
    further, so a three-band tariff bills as three lines at their real rates
    instead of one at the blended average (``Zev.itemize_tariff_bands``).
    Entries still carry ``group_key`` — the tariff-and-bucket they belong to —
    because the money is rounded per group, not per band.

    Iteration yields entries in the order they were first seen, which the
    caller's stable sort relies on to break ties.
    """

    def __init__(self, *, itemize_bands: bool = False):
        self._entries: dict[str, dict] = {}
        self._itemize_bands = itemize_bands
        # (tariff id, bucket, period id) -> (entry key, group key, split)
        self._slots: dict[tuple, tuple] = {}

    def add(
        self,
        *,
        tariff: Tariff,
        quantity: Decimal,
        total: Decimal,
        unit: str,
        base_total: Decimal | None = None,
        bucket: str = "default",
        period=None,
    ) -> None:
        if quantity == 0 and total == 0:
            return
        slot_key = (tariff.id, bucket, period.id if period is not None else None)
        slot = self._slots.get(slot_key)
        if slot is None:
            group_key = f"{tariff.id}:{bucket}"
            # A tariff with one band has nothing to split: keying it by that band
            # would only add a redundant name to a line that already reads right.
            split = (
                self._itemize_bands
                and period is not None
                and len(tariff.periods.all()) > 1
            )
            key = f"{group_key}:{period.id}" if split else group_key
            slot = self._slots[slot_key] = (key, group_key, split)
        key, group_key, split = slot
        entry = self._entries.get(key)
        if entry is None:
            entry = self._entries[key] = {
                "tariff": tariff,
                "quantity": Decimal("0"),
                "total": Decimal("0"),
                "unit": unit,
                "base_total": Decimal("0"),
                "base_signs": set(),
                "bucket": bucket,
                "group_key": group_key,
                "period": period if split else None,
            }
        entry["quantity"] += quantity
        entry["total"] += total
        if base_total is not None:
            entry["base_total"] += base_total
            if base_total:
                entry["base_signs"].add(base_total > 0)

    def __iter__(self):
        return iter(self._entries.values())

    def __len__(self) -> int:
        return len(self._entries)


CATEGORY_SORT_ORDER = {
    TariffCategory.ENERGY: 100,
    TariffCategory.GRID_FEES: 200,
    TariffCategory.LEVIES: 300,
}

ENERGY_TYPE_SORT_ORDER = {
    EnergyType.LOCAL: 10,
    EnergyType.GRID: 20,
    EnergyType.FEED_IN: 30,
    None: 40,
}


@lru_cache(maxsize=1 << 17)
def _band_key(ts: datetime) -> tuple:
    """The parts of ``ts`` that ``resolve_band`` reads, on the Swiss wall clock.

    Cached per instant: every participant of a batch is priced over the same
    readings, so the timezone conversion is paid once per instant, not once
    per reading.
    """
    local = wall_clock(ts)
    return local.month, local.weekday(), local.time()


def _resolve_vat_rate(zev: Zev, period_end: date) -> Decimal:
    """The rate charged *on top of* the subtotal — REGISTERED only.

    NOT_REGISTERED bills prices as entered; INCLUSIVE folds VAT into the line
    totals instead of adding a line, so both return 0 here.
    """
    if zev.vat_mode != VatMode.REGISTERED:
        return Decimal("0")
    return invoice_vat_rate(period_end)


def _month_start(day: date) -> date:
    return date(day.year, day.month, 1)


def _next_month(day: date) -> date:
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


def _count_intersecting_months(start: date, end: date) -> int:
    """How many calendar months touch ``start``..``end`` (same walk as
    ``_months_between``, which owns the cursor loop)."""
    return sum(1 for _ in _months_between(start, end))


def _count_billable_months(tariff: Tariff, period_start: date, period_end: date) -> int:
    overlap_start = max(period_start, tariff.valid_from)
    overlap_end = min(period_end, tariff.valid_to or period_end)
    return _count_intersecting_months(overlap_start, overlap_end)


def _last_overlapping_window(windows: list[tuple], month_start: date, month_end: date):
    """The window that owns one metering point's fee for a month.

    ``windows`` is ``(valid_from, valid_to, allocation_mode, participant_id)``
    for a single metering point; ``month_start``/``month_end`` are the part of
    the calendar month actually billed (already clamped to the tariff/period
    overlap).  Returns ``(valid_from, mode, participant_id)`` of the window
    with the latest ``valid_from`` among those overlapping that range, or
    ``None`` if none overlaps it.

    The non-overlap rule (``MeteringPointAssignment._validate_no_overlap``)
    allows at most one window per metering point at any date, so "last to
    start" is unambiguous.  This is the tie-break that keeps the personal
    and community per-metering-point counts disjoint when a mode switch — or
    a holder change — falls inside a month: the last window to start owns
    the whole month, billed on whichever side it names.  §4.6.1 already
    commits to a tie-break of this shape — months are never prorated, so one
    side always gets the full month.
    """
    best: tuple[date, object, object] | None = None
    for valid_from, valid_to, mode, participant_id in windows:
        if valid_from > month_end or (valid_to is not None and valid_to < month_start):
            continue
        if best is None or valid_from > best[0]:
            best = (valid_from, mode, participant_id)
    return best

def _count_billable_metering_points_by_month(participant: Participant, tariff: Tariff, period_start: date, period_end: date) -> int:
    """How many of the participant's own metering points each billed month covers.

    A metering point counts for a month only if the assignment owning that
    month is the participant's own and ``PERSONAL``
    (``_last_overlapping_window``) — the same per-window care as the
    mode-aware gate in ``generate_invoice`` (§7.3/§7.5): a meter personal in
    one month and community the next counts in the first month and is
    excluded from the second.  The ownership rule also keeps this count
    disjoint from the community count (§4.6.4) when a mode switch falls
    inside a month: the month belongs to exactly one side.  A community
    meter's fee is charged separately, split by weight, in
    ``_price_fixed_fees``.

    ``MeteringPoint.is_active`` is deliberately *not* consulted (#408). It is
    a present-state boolean, and reading it here let an operator action taken
    today rewrite what a past period cost: deactivating a meter in December
    silently reduced the fee already invoiced for January.  Every other input
    to this function is resolved against the billed month, and the fact the
    flag was standing in for — "this meter stopped being billable on date X" —
    is what ``MeteringPointAssignment.valid_to`` already records, per month
    and without rewriting history.  Ending billing means closing the
    assignment; the flag is an inventory status for the meter list, and #406
    removed it from the energy pool for the same reason.
    """
    overlap_start = max(period_start, tariff.valid_from)
    overlap_end = min(period_end, tariff.valid_to or period_end)
    if overlap_start > overlap_end:
        return 0

    # Two fetches, however many months are billed: first the participant's
    # own assignments (which metering points are "theirs" at all), then the
    # FULL window history of those metering points.  Ownership needs every
    # window: a later COMMUNITY window held by the same participant must
    # supersede an earlier PERSONAL one, and a window held by somebody else
    # must be visible too, or the two counters would bill the month twice.
    own_mp_ids = set(
        MeteringPointAssignment.objects.filter(
            participant=participant,
        ).values_list("metering_point_id", flat=True)
    )
    if not own_mp_ids:
        return 0
    windows_by_mp: dict = {}
    for mp_id, vf, vt, mode, pid in MeteringPointAssignment.objects.filter(
        metering_point_id__in=own_mp_ids,
    ).values_list("metering_point_id", "valid_from", "valid_to", "allocation_mode", "participant_id"):
        windows_by_mp.setdefault(mp_id, []).append((vf, vt, mode, pid))

    total_metering_points = 0
    for _month, month_start, month_end in _months_between(overlap_start, overlap_end):
        for mp_id in own_mp_ids:
            owner = _last_overlapping_window(windows_by_mp.get(mp_id, []), month_start, month_end)
            if owner is not None and owner[1] == AllocationMode.PERSONAL and owner[2] == participant.id:
                total_metering_points += 1

    return total_metering_points


def _count_community_metering_points_by_month(zev: Zev, tariff: Tariff, period_start: date, period_end: date) -> dict[date, int]:
    """Metering points whose owning window is ``COMMUNITY``, per month.

    Mirrors ``_count_billable_metering_points_by_month`` — including its
    deliberate blindness to ``MeteringPoint.is_active`` (#408) — but is
    ZEV-wide rather than participant-scoped.  All modes are fetched on purpose —
    dropping the ``COMMUNITY`` filter lets the ownership pick see a
    superseding ``PERSONAL`` window: a meter whose mode switches mid-month
    is billed by whichever side owns the month
    (``_last_overlapping_window``), never by both.

    Feeds the per-metering-point community contribution (§7.5): each
    community meter's fee is charged once per month, then divided between
    eligible participants by weight. Keyed by the first day of the month; a
    month with no community meter is absent, not zero.
    """
    overlap_start = max(period_start, tariff.valid_from)
    overlap_end = min(period_end, tariff.valid_to or period_end)
    if overlap_start > overlap_end:
        return {}

    windows_by_mp: dict = {}
    for mp_id, vf, vt, mode, pid in MeteringPointAssignment.objects.filter(
        metering_point__zev=zev,
    ).values_list("metering_point_id", "valid_from", "valid_to", "allocation_mode", "participant_id"):
        windows_by_mp.setdefault(mp_id, []).append((vf, vt, mode, pid))

    counts: dict[date, int] = {}
    for month, month_start, month_end in _months_between(overlap_start, overlap_end):
        count = sum(
            1
            for _mp_id, windows in windows_by_mp.items()
            if (owner := _last_overlapping_window(windows, month_start, month_end)) is not None
            and owner[1] == AllocationMode.COMMUNITY
        )
        if count:
            counts[month] = count

    return counts


def _overlaps(valid_from: date, valid_to: date | None, start: date, end: date) -> bool:
    """Whether a ``valid_from``/``valid_to`` window touches ``start``..``end``."""
    return valid_from <= end and (valid_to is None or valid_to >= start)


def _months_between(overlap_start: date, overlap_end: date):
    """Yield ``(month, billed_from, billed_to)`` across ``overlap_start``..``overlap_end``.

    ``month`` is the first of the month and identifies it; the other two are
    clamped to the part of it actually covered, which is what membership is
    tested against.
    """
    if overlap_start > overlap_end:
        return

    cursor = _month_start(overlap_start)
    last_month = _month_start(overlap_end)
    while cursor <= last_month:
        next_month = _next_month(cursor)
        yield (
            cursor,
            max(cursor, overlap_start),
            min(next_month - timedelta(days=1), overlap_end),
        )
        cursor = next_month


def _billable_months(tariff: Tariff, period_start: date, period_end: date):
    """Yield ``(month, billed_from, billed_to)`` for each month the fee covers.

    Clamped to the overlap of the invoice period and the tariff's own validity,
    so a period opening mid-month — or a tariff version starting mid-month —
    bills only from that day.
    """
    yield from _months_between(
        max(period_start, tariff.valid_from),
        min(period_end, tariff.valid_to or period_end),
    )


def _count_active_participants_by_month(
    zev: Zev, tariff: Tariff, period_start: date, period_end: date,
    *,
    windows: list[ParticipantWeightWindow] | None = None,
) -> dict[date, int]:
    """How many participants each billed month is shared between.

    Keyed by the first day of the month. A month with nobody active is absent
    rather than zero, so the caller cannot divide by it.

    Counted per month, not once over the period: somebody joining in February
    must not retroactively dilute January's share. This is also what makes the
    fee reconcile against ``generate_invoices_for_zev``, which invoices anyone
    active at *any* point in the period — a member who left in January is
    charged for January alone, and the months after that are divided between
    the members who remain.

    The count comes from the ZEV rather than from whichever invoices happen to
    exist, so generating one participant's invoice on its own yields the same
    share as a full run.
    """
    if windows is None:
        windows = _participant_weight_windows(zev, period_start, period_end)

    counts: dict[date, int] = {}
    for month, billed_from, billed_to in _billable_months(tariff, period_start, period_end):
        # Membership is tested against the billed part of the month, so someone
        # who left before the period opened is not counted into the first
        # month's denominator — they receive no invoice, and counting them
        # would leave the community short.
        active = sum(
            1 for valid_from, valid_to, _weight in windows
            if _overlaps(valid_from, valid_to, billed_from, billed_to)
        )
        if active:
            counts[month] = active

    return counts


def _participant_weight_windows(
    zev: Zev,
    period_start: date,
    period_end: date,
) -> list[ParticipantWeightWindow]:
    """Weight windows for participants overlapping the inclusive period."""
    return list(
        active_during(
            Participant.objects.filter(zev=zev), period_start, period_end,
        ).values_list("valid_from", "valid_to", "allocation_weight")
    )


def _allocation_weight_sum_by_month(
    zev: Zev,
    period_start: date,
    period_end: date,
    tariff: Tariff | None = None,
    *,
    windows: list[ParticipantWeightWindow] | None = None,
) -> dict[date, Decimal]:
    """Sum of ``Participant.allocation_weight`` active in each billed month.

    The weight-keyed counterpart of ``_count_active_participants_by_month``,
    and it must clamp its months exactly the same way, because
    ``_price_fixed_fees`` pairs this denominator with a numerator loop driven
    by ``_billable_months(tariff, ...)``. Passing ``tariff`` clamps to the
    overlap of the invoice period and that tariff's validity; omitting it
    covers the whole period.

    **Pass the tariff whenever one is in play.** Without it, a tariff clipped
    inside the period — a version starting mid-month, say — would count a
    participant who is a member of the calendar month but not of the part of
    it the tariff actually bills. They would sit in the denominator while
    their own numerator loop skips them, so the community would recover less
    than the full fee (issue #465).

    Counted per month, not once over the period: a joiner in February must not
    dilute January's share. Read from ZEV membership, never from sibling
    invoices, so generating one participant's invoice alone yields the same
    share as a full run. A month with no eligible participant is absent, not
    zero, so a caller cannot divide by it.
    """
    if windows is None:
        windows = _participant_weight_windows(zev, period_start, period_end)

    months = (
        _billable_months(tariff, period_start, period_end)
        if tariff is not None
        else _months_between(period_start, period_end)
    )

    sums: dict[date, Decimal] = {}
    for month, billed_from, billed_to in months:
        total = sum(
            (weight for valid_from, valid_to, weight in windows
             if _overlaps(valid_from, valid_to, billed_from, billed_to)),
            Decimal("0"),
        )
        if total > 0:
            sums[month] = total

    return sums


def _allocation_weight_sum_by_date(
    zev: Zev,
    period_start: date,
    period_end: date,
    *,
    windows: list[ParticipantWeightWindow] | None = None,
) -> dict[date, Decimal]:
    """Sum of ``Participant.allocation_weight`` active on each calendar date.

    Date-granular, matching ``participant_on``: feeds shared energy, levies
    and credits, so a mid-period joiner's share starts exactly on their join
    date rather than at the start of the month. A date with no eligible
    participant is absent, not zero.
    """
    if windows is None:
        windows = _participant_weight_windows(zev, period_start, period_end)

    sums: dict[date, Decimal] = {}
    cursor = period_start
    while cursor <= period_end:
        total = sum(
            (weight for valid_from, valid_to, weight in windows
             if valid_from <= cursor and (valid_to is None or valid_to >= cursor)),
            Decimal("0"),
        )
        if total > 0:
            sums[cursor] = total
        cursor += timedelta(days=1)

    return sums


_ENERGY_BILLING_MODES = {BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY}
_SHARED_BILLING_MODES = {BillingMode.SHARED_MONTHLY_FEE, BillingMode.SHARED_YEARLY_FEE}


def _get_item_type(tariff: Tariff) -> str:
    if tariff.billing_mode not in _ENERGY_BILLING_MODES:
        return InvoiceItem.ItemType.CREDIT if (tariff.fixed_price_chf or Decimal("0")) < 0 else InvoiceItem.ItemType.FEE
    if tariff.energy_type == EnergyType.FEED_IN:
        return InvoiceItem.ItemType.FEED_IN
    if tariff.energy_type == EnergyType.GRID:
        return InvoiceItem.ItemType.GRID_ENERGY
    return InvoiceItem.ItemType.LOCAL_ENERGY


# Translations for billing mode description suffixes used in invoice line items.
# Each language maps singular/plural forms for each billing mode.
DESCRIPTION_TRANSLATIONS: dict[str, dict] = {
    "de": {
        "charge_shared": "Anteil Gemeinschaftskosten",
        "yearly_fee_sg": "monatliche Rate der Jahresgebühr",
        "yearly_fee_pl": "monatliche Raten der Jahresgebühr",
        "mp_yearly_sg": "monatliche Rate pro Messpunkt",
        "mp_yearly_pl": "monatliche Raten pro Messpunkt",
        "mp_monthly_sg": "Messpunkt-Monat",
        "mp_monthly_pl": "Messpunkt-Monate",
        "monthly_sg": "Monat",
        "monthly_pl": "Monate",
        "shared_monthly_sg": "Monat, Gemeinschaftskosten anteilig",
        "shared_monthly_pl": "Monate, Gemeinschaftskosten anteilig",
        "shared_yearly_sg": "monatliche Rate der Jahresgebühr, Gemeinschaftskosten anteilig",
        "shared_yearly_pl": "monatliche Raten der Jahresgebühr, Gemeinschaftskosten anteilig",
        "pct_of": "von CHF",
        "community_marker": "Gemeinschaftsanteil",
        "dynamic_effective_rate": "verbrauchsgewichteter dynamischer Durchschnittspreis",
        "pct_average_prefix": "Ø",
    },
    "fr": {
        "charge_shared": "quote-part des frais communs",
        "yearly_fee_sg": "mensualité de la redevance annuelle",
        "yearly_fee_pl": "mensualités de la redevance annuelle",
        "mp_yearly_sg": "mensualité par point de mesure",
        "mp_yearly_pl": "mensualités par point de mesure",
        "mp_monthly_sg": "mois-point de mesure",
        "mp_monthly_pl": "mois-points de mesure",
        "monthly_sg": "mois",
        "monthly_pl": "mois",
        "shared_monthly_sg": "mois, quote-part des frais communs",
        "shared_monthly_pl": "mois, quote-part des frais communs",
        "shared_yearly_sg": "mensualité de la redevance annuelle, quote-part des frais communs",
        "shared_yearly_pl": "mensualités de la redevance annuelle, quote-part des frais communs",
        "pct_of": "de CHF",
        "community_marker": "Part communautaire",
        "dynamic_effective_rate": "prix dynamique moyen pondéré par la consommation",
        "pct_average_prefix": "Ø",
    },
    "it": {
        "charge_shared": "quota dei costi comuni",
        "yearly_fee_sg": "rata mensile della tariffa annuale",
        "yearly_fee_pl": "rate mensili della tariffa annuale",
        "mp_yearly_sg": "rata mensile per punto di misurazione",
        "mp_yearly_pl": "rate mensili per punto di misurazione",
        "mp_monthly_sg": "mese-punto di misurazione",
        "mp_monthly_pl": "mesi-punto di misurazione",
        "monthly_sg": "mese",
        "monthly_pl": "mesi",
        "shared_monthly_sg": "mese, quota dei costi comuni",
        "shared_monthly_pl": "mesi, quota dei costi comuni",
        "shared_yearly_sg": "rata mensile della tariffa annuale, quota dei costi comuni",
        "shared_yearly_pl": "rate mensili della tariffa annuale, quota dei costi comuni",
        "pct_of": "di CHF",
        "community_marker": "Quota comunitaria",
        "dynamic_effective_rate": "prezzo dinamico medio ponderato per il consumo",
        "pct_average_prefix": "Ø",
    },
    "en": {
        "charge_shared": "share of community costs",
        "yearly_fee_sg": "monthly installment of annual fee",
        "yearly_fee_pl": "monthly installments of annual fee",
        "mp_yearly_sg": "monthly installment per metering point",
        "mp_yearly_pl": "monthly installments per metering point",
        "mp_monthly_sg": "metering-point month",
        "mp_monthly_pl": "metering-point months",
        "monthly_sg": "month",
        "monthly_pl": "months",
        "shared_monthly_sg": "month, share of community costs",
        "shared_monthly_pl": "months, share of community costs",
        "shared_yearly_sg": "monthly installment of annual fee, share of community costs",
        "shared_yearly_pl": "monthly installments of annual fee, share of community costs",
        "pct_of": "of CHF",
        "community_marker": "Community share",
        "dynamic_effective_rate": "consumption-weighted dynamic average rate",
        "pct_average_prefix": "Ø",
    },
}


# Billing mode -> (singular key, plural key) into DESCRIPTION_TRANSLATIONS.
# Module-level so the per-line render below is a lookup, not a rebuilt table.
# Only the per-metering-point variants take the community marker; the shared
# modes already name the community cost and plain fees never carry it.
_TIME_FEE_UNIT_KEYS = {
    BillingMode.YEARLY_FEE: ("yearly_fee_sg", "yearly_fee_pl"),
    BillingMode.PER_METERING_POINT_YEARLY_FEE: ("mp_yearly_sg", "mp_yearly_pl"),
    BillingMode.PER_METERING_POINT_MONTHLY_FEE: ("mp_monthly_sg", "mp_monthly_pl"),
    BillingMode.SHARED_MONTHLY_FEE: ("shared_monthly_sg", "shared_monthly_pl"),
    BillingMode.SHARED_YEARLY_FEE: ("shared_yearly_sg", "shared_yearly_pl"),
    BillingMode.MONTHLY_FEE: ("monthly_sg", "monthly_pl"),
}


def _build_description(
    tariff: Tariff,
    period_start: date,
    period_end: date,
    quantity: Decimal,
    lang: str = "de",
    *,
    base_rate: Decimal | None = None,
    bucket: str = "default",
    period=None,
    effective_percentage: Decimal | None = None,
) -> str:
    t = DESCRIPTION_TRANSLATIONS.get(lang, DESCRIPTION_TRANSLATIONS["de"])
    # ``period`` is set only on a line the ZEV chose to itemise by band. The
    # band is named the way the participation contract names it, so the two
    # documents agree on what "Peak" or "HT" means.
    band = (
        band_description(period, band_translations_for(lang))
        if period is not None
        else None
    )
    # Every "shared" bucket ("shared", "shared_producer_credit") is a
    # community-metering-point line (§7.6) — distinct from the pre-existing
    # SHARED_MONTHLY_FEE/SHARED_YEARLY_FEE wording above, which already names
    # itself as a community cost and is never tagged with this marker.
    community = bucket.startswith("shared")
    marker = t["community_marker"]

    if tariff.billing_mode == BillingMode.ENERGY:
        # The band is set off with a dash rather than parenthesised: band names
        # carry their own brackets ("HT (Hochtarif)"), and nesting them inside
        # another pair reads as a typo. The community marker keeps its
        # parentheses, so a line can carry both without ambiguity.
        if tariff.dynamic_source_id:
            named = f"{tariff.name} – {t['dynamic_effective_rate']}"
        else:
            named = f"{tariff.name} – {band}" if band else tariff.name
        return f"{named} ({marker})" if community else named
    if tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
        # Itemised by band: the band's own percentage, named like an energy
        # band (dash, no averaging — there is only one band's worth of
        # quantity in this line). Not itemised: the tariff's single
        # percentage when every band it billed shares one, else the blended
        # (Ø) percentage `effective_percentage` carries. A 0% band bills
        # nothing and adds no quantity to the line, so it does not count: a
        # 0%/90% tariff's line is billed at exactly 90%, not at an average.
        if period is not None:
            pct = period.percentage or Decimal("0")
            avg_prefix = ""
        else:
            band_percentages = {
                p.percentage for p in tariff.periods.all() if p.percentage
            }
            if len(band_percentages) <= 1:
                pct = next(iter(band_percentages), Decimal("0"))
                avg_prefix = ""
            elif effective_percentage is None:
                return f"{tariff.name} ({marker})" if community else tariff.name
            else:
                pct = effective_percentage
                avg_prefix = f"{t['pct_average_prefix']} "
        # Format: remove trailing zeros (50.00 → 50, 33.50 → 33.5)
        pct_str = f"{pct:f}".rstrip("0").rstrip(".")
        suffix = f", {marker}" if community else ""
        if period is not None:
            named = f"{tariff.name} – {band}"
        else:
            named = tariff.name
        if base_rate is not None:
            base_str = f"{base_rate:f}".rstrip("0").rstrip(".")
            return f"{named} ({avg_prefix}{pct_str}% {t['pct_of']} {base_str}/kWh{suffix})"
        return f"{named} ({avg_prefix}{pct_str}%{suffix})"

    months = int(quantity)

    sg_key, pl_key = _TIME_FEE_UNIT_KEYS.get(
        tariff.billing_mode, ("monthly_sg", "monthly_pl")
    )
    suffix = t[sg_key] if months == 1 else t[pl_key]
    if community and tariff.billing_mode in (
        BillingMode.PER_METERING_POINT_YEARLY_FEE,
        BillingMode.PER_METERING_POINT_MONTHLY_FEE,
    ):
        suffix = f"{suffix}, {marker}"
    return f"{tariff.name} ({months} {suffix})"


def _build_sort_order(tariff: Tariff) -> int:
    category_rank = CATEGORY_SORT_ORDER.get(tariff.category, 900)
    energy_rank = ENERGY_TYPE_SORT_ORDER.get(tariff.energy_type, 40)
    mode_rank = {
        BillingMode.ENERGY: 0,
        BillingMode.PERCENTAGE_OF_ENERGY: 1,
        BillingMode.MONTHLY_FEE: 2,
        BillingMode.YEARLY_FEE: 3,
        BillingMode.PER_METERING_POINT_MONTHLY_FEE: 4,
        BillingMode.PER_METERING_POINT_YEARLY_FEE: 5,
        BillingMode.SHARED_MONTHLY_FEE: 6,
        BillingMode.SHARED_YEARLY_FEE: 7,
    }.get(tariff.billing_mode, 9)
    return category_rank + energy_rank + mode_rank


def _price_fixed_fees(
    participant, tariffs, period_start, period_end, accumulator,
    *,
    generation_context: InvoiceGenerationContext,
) -> None:
    """Charge the tariffs that bill by time rather than by energy.

    Counted once per invoice, not once per reading: a fee applies to every
    calendar month the period touches, and the per-metering-point variants
    multiply that by how many points the participant held in those months.
    Yearly fees are charged as twelfths.

    The ``SHARED_*`` modes divide one community-wide amount between the
    members active in each month, so their total is built month by month
    rather than as ``quantity * unit_price``. The per-metering-point modes
    bill personal and community metering points separately (§7.5): month
    ownership (``_last_overlapping_window``) makes the two counts disjoint
    even when a mode switch or holder change falls inside a month, and each
    community-owned meter-month contributes a weight-split ``bucket="shared"``
    share — ``split_key`` plays no part here, since a community meter's cost
    always allocates by weight.

    The call-scoped ``InvoiceGenerationContext`` caches each tariff's
    community-wide denominator on first use.
    """
    def weight_sums_for(tariff: Tariff) -> dict[date, Decimal]:
        if tariff.pk not in generation_context.weight_sums_by_tariff:
            generation_context.weight_sums_by_tariff[tariff.pk] = (
                _allocation_weight_sum_by_month(
                    participant.zev,
                    period_start,
                    period_end,
                    tariff,
                    windows=generation_context.weight_windows,
                )
            )
        return generation_context.weight_sums_by_tariff[tariff.pk]

    def participant_counts_for(tariff: Tariff) -> dict[date, int]:
        if tariff.pk not in generation_context.participant_counts_by_tariff:
            generation_context.participant_counts_by_tariff[tariff.pk] = (
                _count_active_participants_by_month(
                    participant.zev,
                    tariff,
                    period_start,
                    period_end,
                    windows=generation_context.weight_windows,
                )
            )
        return generation_context.participant_counts_by_tariff[tariff.pk]

    for tariff in tariffs:
        if tariff.billing_mode in _ENERGY_BILLING_MODES:
            continue
        month_count = _count_billable_months(tariff, period_start, period_end)
        if month_count <= 0:
            continue

        per_metering_point = tariff.billing_mode in (
            BillingMode.PER_METERING_POINT_MONTHLY_FEE,
            BillingMode.PER_METERING_POINT_YEARLY_FEE,
        )
        shared = tariff.billing_mode in _SHARED_BILLING_MODES
        yearly = tariff.billing_mode in (
            BillingMode.YEARLY_FEE,
            BillingMode.PER_METERING_POINT_YEARLY_FEE,
            BillingMode.SHARED_YEARLY_FEE,
        )

        unit_price = tariff.fixed_price_chf or Decimal("0")
        if yearly:
            unit_price = unit_price / Decimal("12")

        if per_metering_point:
            # Personal and community metering points are counted, and billed,
            # separately (§7.5): the split_key mechanism above is only for
            # SHARED_* fees, since the cost being divided here belongs to a
            # community *meter*, which always allocates by weight.
            quantity = Decimal(_count_billable_metering_points_by_month(
                participant, tariff, period_start, period_end))
            if quantity > 0:
                accumulator.add(
                    tariff=tariff, quantity=quantity, total=quantity * unit_price, unit="month",
                )

            community_counts = _count_community_metering_points_by_month(
                participant.zev, tariff, period_start, period_end)
            if community_counts:
                weight_sums = weight_sums_for(tariff)
                shared_total = Decimal("0")
                shared_months = 0
                for month, billed_from, billed_to in _billable_months(tariff, period_start, period_end):
                    count = community_counts.get(month)
                    denominator = weight_sums.get(month)
                    if not count or not denominator or not _overlaps(
                        participant.valid_from, participant.valid_to, billed_from, billed_to
                    ):
                        continue
                    shared_total += unit_price * Decimal(count) * participant.allocation_weight / denominator
                    shared_months += 1
                if shared_months > 0 and not _is_zero_chf(shared_total):
                    accumulator.add(
                        tariff=tariff, quantity=Decimal(shared_months), total=shared_total,
                        unit="month", bucket="shared",
                    )
            continue

        quantity = Decimal(month_count)

        if shared:
            # split_key picks the denominator: WEIGHT normalizes by
            # allocation_weight (community-meter allocation always uses
            # weight; this is what lets a SHARED_* fee opt into the same
            # key). EQUAL is today's headcount split — the numerator is 1
            # and the denominator is the same participant count, so it is
            # arithmetically identical to the pre-split_key behaviour.
            # Both branches clamp their months to this tariff's validity, so
            # the two keys agree exactly when every weight is 1.
            if tariff.split_key == SplitKey.WEIGHT:
                shares = weight_sums_for(tariff)
                numerator = participant.allocation_weight
            else:
                shares = participant_counts_for(tariff)
                numerator = Decimal("1")
            total = Decimal("0")
            charged_months = 0
            for month, billed_from, billed_to in _billable_months(tariff, period_start, period_end):
                denominator = shares.get(month)
                # Only the months this participant was actually a member of:
                # the denominator is community-wide, but the numerator is not.
                # Charging every month the fee was live would bill a mid-period
                # joiner for the months before they arrived.
                if not denominator or not _overlaps(
                    participant.valid_from, participant.valid_to, billed_from, billed_to
                ):
                    continue
                total += unit_price * numerator / denominator
                charged_months += 1
            # Skip months without membership, and shares that round to
            # CHF 0.00 — a zero-weight member of a WEIGHT-split fee would
            # otherwise get a "N Monate / CHF 0.00" line, and a shared fee
            # configured at CHF 0.00 (either split key) would print a zero
            # share of nothing (§4.6.3).  Plain, non-shared fees keep their
            # CHF 0.00 line: there the point of the line is to show the fee
            # exists, and they never reach this branch.
            if charged_months == 0 or _is_zero_chf(total):
                continue
            # Quantity is the months this participant is charged for, so
            # the line reads "2 months" and the derived unit price comes
            # out as their average monthly share — the figure they want
            # to see.
            quantity = Decimal(charged_months)
        else:
            total = quantity * unit_price

        accumulator.add(
            tariff=tariff,
            quantity=quantity,
            total=total,
            unit="month",
        )


def _round_to_group_total(raw_totals: list[Decimal], target: Decimal) -> list[Decimal]:
    """Round each line to the centime so the lines sum exactly to ``target``.

    Rounding each band on its own would let a tariff's lines add up to a
    centime or two either side of what that tariff actually costs, and the
    invoice would show a total nobody can reproduce from the lines above it.
    So the tariff's total is rounded once and the difference is handed to the
    lines that lost the most in their own rounding — largest first, ties
    broken by magnitude and then position, so the same invoice always
    distributes it the same way.
    """
    quantized = [total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for total in raw_totals]
    drift = target - sum(quantized)
    if drift == 0 or not quantized:
        return quantized

    step = Decimal("0.01") if drift > 0 else Decimal("-0.01")
    order = sorted(
        range(len(raw_totals)),
        key=lambda i: (-abs(raw_totals[i] - quantized[i]), -abs(raw_totals[i]), i),
    )
    centimes = int((abs(drift) / Decimal("0.01")).to_integral_value(rounding=ROUND_HALF_UP))
    for position in range(centimes):
        quantized[order[position % len(order)]] += step
    return quantized


# What the ZEV pays a producer for their solar electricity; kept out of the
# VAT base (#957, tariffs spec §4.8).
PRODUCER_CREDIT_BUCKETS = frozenset({"producer_credit", "shared_producer_credit"})


def _build_item_payloads(
    accumulator, *, gross_rate: Decimal = Decimal("0")
) -> tuple[list, Decimal, Decimal]:
    """Turn accumulated totals into rounded line-item payloads plus the subtotal.

    Lines are rounded per tariff-and-bucket group rather than one by one, so a
    tariff split into band lines still costs what that tariff costs and the
    subtotal is the sum of what is printed. A group is a single line unless
    the ZEV itemises bands, in which case the group is that tariff's bands.

    ``gross_rate`` is non-zero only for a ZEV on ``VatMode.INCLUSIVE``: each
    positive VAT-bearing line (grid energy, grid fees, levies, metering) has its raw
    total multiplied by ``1 + gross_rate`` before rounding, so the derived
    unit price comes out gross too. The third return value is the
    non-recoverable VAT thus folded in, summed over those lines.
    """
    groups: dict[str, list[dict]] = {}
    for entry in accumulator:
        if Decimal(entry["quantity"]) == 0 and Decimal(entry["total"]) == 0:
            continue
        groups.setdefault(entry["group_key"], []).append(entry)

    payloads = []
    subtotal = Decimal("0")
    embedded_vat = Decimal("0")
    for entries in groups.values():
        # Grossing is decided per line, as it was when a group was always one
        # line: the classifier reads the tariff, and a credit (a negative
        # total) carries no input VAT to fold in.
        grossed_flags = [
            bool(gross_rate)
            and Decimal(entry["total"]) > 0
            and bears_input_vat(entry["tariff"])
            for entry in entries
        ]
        raw_totals = [
            Decimal(entry["total"]) * (Decimal("1") + gross_rate) if grossed else Decimal(entry["total"])
            for entry, grossed in zip(entries, grossed_flags)
        ]
        group_total = sum(raw_totals).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        line_totals = _round_to_group_total(raw_totals, group_total)
        subtotal += group_total

        for entry, raw_total, line_total, grossed in zip(
            entries, raw_totals, line_totals, grossed_flags
        ):
            if grossed:
                net = (line_total / (Decimal("1") + gross_rate)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                embedded_vat += line_total - net

            quantity = Decimal(entry["quantity"])
            # The unit price stays the band's real rate, derived from the
            # unrounded total: the centime a line may have taken from the
            # group's rounding belongs on the total, not on the rate.
            unit_price = (
                (raw_total / quantity).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
                if quantity != 0
                else Decimal("0")
            )
            raw_base_total = entry.get("base_total", Decimal("0"))
            # The blended percentage a multi-band, unitemised percentage line
            # actually billed at — derived from what was billed before
            # grossing, not from the (VAT-inclusive) rounded total, so it
            # reads as the tariff's own rate rather than a VAT artefact. Its
            # magnitude, so credits and negative bases stay positive; None when
            # the bases had both signs (+0.20 at 50% with -0.19 at 70% reads
            # 330%, no average of the bands) or sum to zero.
            effective_percentage = (
                (abs(Decimal(entry["total"]) / raw_base_total) * Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if raw_base_total
                and len(entry["base_signs"]) < 2
                and entry["tariff"].billing_mode == BillingMode.PERCENTAGE_OF_ENERGY
                else None
            )
            payloads.append({
                "tariff": entry["tariff"],
                "quantity": quantity.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
                "unit": str(entry["unit"]),
                "unit_price": unit_price,
                "total": line_total,
                "base_rate": (raw_base_total / quantity).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP) if quantity and raw_base_total else None,
                "bucket": entry["bucket"],
                "period": entry.get("period"),
                "effective_percentage": effective_percentage,
            })

    return (
        payloads,
        subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        embedded_vat.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    )


def _is_zero_chf(total: Decimal) -> bool:
    """Whether ``total`` renders as CHF 0.00 under §5 rounding."""
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == 0


def _price_energy(acc, tariffs, energy_type, quantity, ts, day, *, sign, reading_resolution, bucket="default"):
    """Price one (energy_type, quantity) at a timestamp. sign=-1 for credits."""
    energy, percentage = tariffs.rates(energy_type, ts, day, reading_resolution=reading_resolution)
    for tariff, price, period in energy:
        acc.add(
            tariff=tariff,
            quantity=quantity,
            total=sign * (quantity * price),
            unit="kWh",
            bucket=bucket,
            period=period,
        )
    for tariff, effective_price, grid_base, period in percentage:
        acc.add(
            tariff=tariff,
            quantity=quantity,
            total=sign * (quantity * effective_price),
            unit="kWh",
            # Keeps the grid base's sign, whether charge or credit.
            base_total=quantity * grid_base,
            bucket=bucket,
            period=period,
        )


def _feed_in_value(tariffs, quantity, ts, day, reading_resolution) -> Decimal | None:
    """What ``quantity`` kWh would have earned as feed-in at ``ts``.

    Priced through the same funnel as the real feed-in credit, so a fetched
    series and its minimum apply. None when it cannot be priced: no feed-in
    tariff covers ``day``, or a fetched series cannot price the reading. The
    caller treats that as "unknown" rather than failing the invoice, since
    this figure is informational and the sale itself is billed at the local
    price.
    """
    active = tariffs.energy(EnergyType.FEED_IN, day)
    if not active:
        return None
    try:
        return sum(
            (quantity * tariffs.price_at(tariff, ts, reading_resolution=reading_resolution)[0] for tariff in active),
            Decimal("0"),
        )
    except DynamicTariffError:
        return None


@transaction.atomic
def generate_invoice(
    participant: Participant,
    period_start: date,
    period_end: date,
    generation_context: InvoiceGenerationContext | None = None,
    *,
    preview: bool = False,
) -> Invoice:
    """
    Generate (or regenerate) an invoice for a participant for the given period.
    Replaces overlapping drafts and never-approved cancelled invoices.
    Raises ValueError if an approved, sent or paid invoice overlaps.

    Batch callers pass an ``InvoiceGenerationContext`` with precomputed
    ZEV-period denominators. The single-invoice path omits it and derives the
    same values on demand. Preview returns an unsaved invoice with the same
    calculated amounts, without replacing overlaps or reserving a number.
    """
    # Match restore's ZEV-first order without serializing other generators (ADR 0038).
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT "id" FROM "zev_zev" WHERE "id" = %s FOR KEY SHARE',
                [participant.zev_id],
            )
    # Lock even when no invoice exists, before checking or deleting overlaps.
    # Selecting only the PK avoids locking a shared party via the manager's join.
    if not preview:
        Participant.objects.select_for_update().values("pk").get(pk=participant.pk)
    zev = participant.zev

    if generation_context is not None:
        generation_context.validate_for(participant, period_start, period_end)
    # Keep previous drafts until replacement succeeds; rollback preserves their credits and flags.
    if not preview:
        lock_billing_inputs(zev)
    doomed_invoice_ids = [] if preview else _replaceable_overlapping_invoice_ids(participant, period_start, period_end)
    if generation_context is None:
        generation_context = InvoiceGenerationContext.build(
            zev, period_start, period_end,
        )

    readings = _gather_period_readings(
        participant, period_start, period_end, generation_context=generation_context,
    )
    zev_consumption_by_ts = readings.zev_consumption_by_ts
    zev_production_by_ts = readings.zev_production_by_ts

    # ─── 6. Fetch applicable tariffs ─────────────────────────────────────
    tariffs_list = list(
        Tariff.objects.filter(zev=zev).prefetch_related("periods")
    )
    dynamic_tariffs = [
        tariff for tariff in tariffs_list
        if tariff.dynamic_source_id
        and is_active_during(tariff, period_start, period_end)
    ]
    dynamic_source_ids = {
        source_id for tariff in dynamic_tariffs
        for source_id in (tariff.dynamic_source_id, tariff.rmp_source_id) if source_id is not None
    }
    sources = fetch_sources(dynamic_source_ids, lock=not preview)
    sources_by_id = {source.pk: source for source in sources}
    for tariff in dynamic_tariffs:
        tariff.dynamic_source = sources_by_id[tariff.dynamic_source_id]
        if tariff.rmp_source_id:
            tariff.rmp_source = sources_by_id[tariff.rmp_source_id]
        _validate_dynamic_tariff(tariff)
        _validate_premium_meter_resolution(tariff, period_start, period_end, generation_context)
    _validate_dynamic_allocation_resolutions(dynamic_tariffs, zev.pk, *period_window(period_start, period_end))
    # A previous participant may have rolled back, or maintenance may have run
    # between invoices. Never reuse prices after releasing their source locks.
    generation_context._dynamic_series_cache.clear()
    # INCLUSIVE folds non-recoverable VAT into the line totals; the other
    # modes leave prices untouched here (REGISTERED adds a line below).
    gross_rate = invoice_vat_rate(period_end) if zev.vat_mode == VatMode.INCLUSIVE else Decimal("0")
    tariffs = TariffResolver(tariffs_list, generation_context, input_vat_rate=gross_rate)
    # ─── 7. Per-reading HT/NT-aware pricing with timestamp allocation ─────
    local_kwh_acc = Decimal("0")
    grid_kwh_acc = Decimal("0")

    skipped_consumption_readings = 0
    skipped_consumption_kwh = Decimal("0")
    # Reading ids already counted as personal gaps: a mixed-mode meter is in
    # both the personal and the community queryset, and its gap readings must
    # be counted exactly once, so the community loops skip them.  The set
    # holds only gap readings — bounded by the assignment gaps in the period,
    # not by the reading volume: even a year-long unassigned stretch at
    # 15-minute resolution is ~35k UUIDs (~4 MB) — which is why the loops can
    # stream everything else with ``.iterator()`` and still deduplicate here.
    personal_gap_reading_ids: set = set()

    items_accumulator = ItemAccumulator(itemize_bands=zev.itemize_tariff_bands)
    windows = readings.assignment_windows

    for reading_id, ts, day, assignment, energy_kwh, reading_resolution in _reading_rows(
        readings.participant_consumption, windows,
    ):
        if assignment is None:
            # A true gap: no assignment covers this timestamp. Belongs to
            # nobody in this billing run.
            personal_gap_reading_ids.add(reading_id)
            skipped_consumption_readings += 1
            skipped_consumption_kwh += energy_kwh
            continue
        if assignment.allocation_mode != AllocationMode.PERSONAL or assignment.holder_id != participant.id:
            # Community energy (billed in the community loop below) or
            # somebody else's meter (billed on their own invoice) — neither
            # is a gap, so the skip counters must not count it (§7.3).
            continue
        participant_kwh = energy_kwh
        zev_consumption_at_ts = zev_consumption_by_ts.get(ts, Decimal("0"))
        zev_production_at_ts = zev_production_by_ts.get(ts, Decimal("0"))

        r_local, r_grid = split_consumption(
            participant_kwh, zev_consumption_at_ts, zev_production_at_ts
        )

        local_kwh_acc += r_local
        grid_kwh_acc += r_grid

        for energy_type, quantity in ((EnergyType.LOCAL, r_local), (EnergyType.GRID, r_grid)):
            if quantity <= 0:
                continue
            _price_energy(
                items_accumulator, tariffs, energy_type, quantity, ts, day,
                sign=1, reading_resolution=reading_resolution,
            )

    exported_kwh_acc = Decimal("0")
    # Locally sold kWh and what they would have earned as feed-in; the latter
    # stays None once any interval cannot be priced (see _feed_in_value).
    local_sold_kwh_acc = Decimal("0")
    local_sale_feed_in_acc: Decimal | None = Decimal("0")

    skipped_production_readings = 0
    skipped_production_kwh = Decimal("0")

    for reading_id, ts, day, assignment, energy_kwh, reading_resolution in _reading_rows(
        readings.participant_production, windows,
    ):
        if assignment is None:
            personal_gap_reading_ids.add(reading_id)
            skipped_production_readings += 1
            skipped_production_kwh += energy_kwh
            continue
        if assignment.allocation_mode != AllocationMode.PERSONAL or assignment.holder_id != participant.id:
            continue
        produced_kwh = energy_kwh

        zev_production_at_ts = zev_production_by_ts.get(ts, Decimal("0"))
        zev_consumption_at_ts = zev_consumption_by_ts.get(ts, Decimal("0"))

        local_sold_kwh, exported_kwh = split_production(
            produced_kwh, zev_production_at_ts, zev_consumption_at_ts
        )

        exported_kwh_acc += exported_kwh

        if local_sold_kwh > 0:
            _price_energy(
                items_accumulator, tariffs, EnergyType.LOCAL, local_sold_kwh, ts, day,
                sign=-1, bucket="producer_credit", reading_resolution=reading_resolution,
            )
            local_sold_kwh_acc += local_sold_kwh
            if local_sale_feed_in_acc is not None:
                value = _feed_in_value(tariffs, local_sold_kwh, ts, day, reading_resolution)
                local_sale_feed_in_acc = None if value is None else local_sale_feed_in_acc + value

        if exported_kwh > 0:
            for tariff in tariffs.energy(EnergyType.FEED_IN, day):
                price, period = tariffs.price_at(tariff, ts, reading_resolution=reading_resolution)
                items_accumulator.add(
                    tariff=tariff,
                    quantity=exported_kwh,
                    total=-(exported_kwh * price),
                    unit="kWh",
                    period=period,
                )

    # ─── Community-allocated energy (§7.4) ─────────────────────────────────
    # Price once, allocate second: each community reading is priced with the
    # ordinary tariff resolution and split against the same physical ZEV
    # totals used above (which already include community meters), then the
    # resulting kWh/CHF are divided by this participant's date-granular
    # weight share. Fed into the same open accumulators as the personal
    # loops, so total_local_kwh/total_grid_kwh/total_feed_in_kwh include
    # shared energy.
    skipped_community_consumption_readings = 0
    skipped_community_consumption_kwh = Decimal("0")
    for reading_id, ts, day, assignment, energy_kwh, reading_resolution in _reading_rows(
        readings.community_consumption, windows,
    ):
        if assignment is None:
            # A true gap: no assignment covers this timestamp — belongs to
            # nobody. Counted here only if the personal loops did not already
            # count it (a mixed-mode meter appears in both querysets).
            if reading_id not in personal_gap_reading_ids:
                skipped_community_consumption_readings += 1
                skipped_community_consumption_kwh += energy_kwh
            continue
        if assignment.allocation_mode != AllocationMode.COMMUNITY:
            continue  # personal window — billed in the personal loop above
        if not _overlaps(participant.valid_from, participant.valid_to, day, day):
            continue  # a mid-period joiner/leaver pays no share outside their own membership
        weight_sum = readings.weight_sum_by_date.get(day)
        if not weight_sum:
            continue
        share = participant.allocation_weight / weight_sum

        zev_consumption_at_ts = zev_consumption_by_ts.get(ts, Decimal("0"))
        zev_production_at_ts = zev_production_by_ts.get(ts, Decimal("0"))
        r_local, r_grid = split_consumption(
            energy_kwh, zev_consumption_at_ts, zev_production_at_ts
        )
        shared_local = r_local * share
        shared_grid = r_grid * share

        local_kwh_acc += shared_local
        grid_kwh_acc += shared_grid

        for energy_type, quantity in ((EnergyType.LOCAL, shared_local), (EnergyType.GRID, shared_grid)):
            if quantity <= 0:
                continue
            _price_energy(
                items_accumulator, tariffs, energy_type, quantity, ts, day,
                sign=1, bucket="shared", reading_resolution=reading_resolution,
            )

    skipped_community_production_readings = 0
    skipped_community_production_kwh = Decimal("0")
    for reading_id, ts, day, assignment, energy_kwh, reading_resolution in _reading_rows(
        readings.community_production, windows,
    ):
        if assignment is None:
            if reading_id not in personal_gap_reading_ids:
                skipped_community_production_readings += 1
                skipped_community_production_kwh += energy_kwh
            continue
        if assignment.allocation_mode != AllocationMode.COMMUNITY:
            continue
        if not _overlaps(participant.valid_from, participant.valid_to, day, day):
            continue
        weight_sum = readings.weight_sum_by_date.get(day)
        if not weight_sum:
            continue
        share = participant.allocation_weight / weight_sum

        zev_production_at_ts = zev_production_by_ts.get(ts, Decimal("0"))
        zev_consumption_at_ts = zev_consumption_by_ts.get(ts, Decimal("0"))
        local_sold_kwh, exported_kwh = split_production(
            energy_kwh, zev_production_at_ts, zev_consumption_at_ts
        )
        shared_local_sold = local_sold_kwh * share
        shared_exported = exported_kwh * share

        exported_kwh_acc += shared_exported

        if shared_local_sold > 0:
            _price_energy(
                items_accumulator, tariffs, EnergyType.LOCAL, shared_local_sold, ts, day,
                sign=-1, bucket="shared_producer_credit", reading_resolution=reading_resolution,
            )
            local_sold_kwh_acc += shared_local_sold
            if local_sale_feed_in_acc is not None:
                value = _feed_in_value(tariffs, shared_local_sold, ts, day, reading_resolution)
                local_sale_feed_in_acc = None if value is None else local_sale_feed_in_acc + value

        if shared_exported > 0:
            for tariff in tariffs.energy(EnergyType.FEED_IN, day):
                price, period = tariffs.price_at(tariff, ts, reading_resolution=reading_resolution)
                items_accumulator.add(
                    tariff=tariff,
                    quantity=shared_exported,
                    total=-(shared_exported * price),
                    unit="kWh",
                    bucket="shared",
                    period=period,
                )

    _price_fixed_fees(
        participant, tariffs_list, period_start, period_end, items_accumulator,
        generation_context=generation_context,
    )

    if skipped_consumption_readings or skipped_production_readings or \
       skipped_community_consumption_readings or skipped_community_production_readings:
        logger.warning(
            "Invoice for participant %s (period %s..%s) excluded %d personal consumption "
            "reading(s) / %s kWh, %d personal production reading(s) / %s kWh, "
            "%d community consumption reading(s) / %s kWh and "
            "%d community production reading(s) / %s kWh "
            "that fall in assignment gaps within the period",
            participant.id,
            period_start,
            period_end,
            skipped_consumption_readings,
            skipped_consumption_kwh,
            skipped_production_readings,
            skipped_production_kwh,
            skipped_community_consumption_readings,
            skipped_community_consumption_kwh,
            skipped_community_production_readings,
            skipped_community_production_kwh,
        )

    local_kwh = local_kwh_acc.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    grid_kwh = grid_kwh_acc.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    item_payloads, subtotal, embedded_vat_chf = _build_item_payloads(
        items_accumulator, gross_rate=gross_rate
    )

    # One-off charges (#924) are billed as they are entered: no inclusive-mode
    # grossing, and a pass-through charge stays out of the VAT base below.
    charge_lines = generation_context.charge_lines(zev, participant.pk)
    subtotal += sum((line.total_chf for line in charge_lines), Decimal("0"))

    # VAT is charged on the ZEV's own supplies; producer credits only settle (#957).
    producer_credit_chf = sum(
        (p["total"] for p in item_payloads if p["bucket"] in PRODUCER_CREDIT_BUCKETS),
        Decimal("0"),
    )
    pass_through_chf = pass_through_total(charge_lines)
    vat_base_chf = subtotal - producer_credit_chf - pass_through_chf
    vat_rate = _resolve_vat_rate(zev, period_end)
    vat_chf = (vat_base_chf * vat_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Rounding to 5 Rappen is applied to the payable total only: lines and VAT
    # stay as calculated and the difference is kept apart (invoices.rounding).
    rounding_chf = rounding_difference(subtotal + vat_chf, rounding_step(zev))
    total_chf = subtotal + vat_chf + rounding_chf

    # ─── 8. Create invoice ────────────────────────────────────────────────
    invoice_values = dict(
        zev=zev,
        participant=participant,
        period_start=period_start,
        period_end=period_end,
        status=InvoiceStatus.DRAFT,
        total_local_kwh=local_kwh,
        total_grid_kwh=grid_kwh,
        total_feed_in_kwh=exported_kwh_acc.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        total_local_sold_kwh=local_sold_kwh_acc.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        local_sale_chf=Decimal("0") - producer_credit_chf,
        local_sale_feed_in_chf=(
            None
            if local_sale_feed_in_acc is None
            else local_sale_feed_in_acc.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ),
        subtotal_chf=subtotal,
        vat_rate=vat_rate,
        vat_base_chf=vat_base_chf if zev.vat_mode == VatMode.REGISTERED else None,
        pass_through_chf=pass_through_chf if zev.vat_mode == VatMode.REGISTERED else Decimal("0"),
        vat_chf=vat_chf,
        embedded_vat_chf=embedded_vat_chf if zev.vat_mode == VatMode.INCLUSIVE else None,
        rounding_chf=rounding_chf,
        total_chf=total_chf,
        due_date=timezone.localdate() + timedelta(days=zev.payment_term_days),
        issuer=generation_context.issuer(zev),
        recipient=build_recipient(participant),
    )
    if preview:
        return Invoice(**invoice_values)
    invoice_number = zev.next_invoice_number()
    # Use the same locked bank settings for the issuer and reference.
    invoice_values["issuer"] = {**invoice_values["issuer"], "iban": zev.bank_iban, "bank_name": zev.bank_name}
    invoice = create_invoice_with_reference(invoice_number=invoice_number, **invoice_values)
    # ─── 9. Create line items ─────────────────────────────────────────────
    items = []
    for payload in sorted(item_payloads, key=lambda entry: (_build_sort_order(entry["tariff"]), entry["tariff"].name.lower())):
        tariff = payload["tariff"]
        lang = participant.zev.invoice_language or "de"
        items.append(InvoiceItem(
            invoice=invoice,
            item_type=_get_item_type(tariff),
            tariff_category=tariff.category,
            description=_build_description(
                tariff, period_start, period_end, payload["quantity"], lang,
                base_rate=payload.get("base_rate"), bucket=payload["bucket"],
                period=payload.get("period"),
                effective_percentage=payload.get("effective_percentage"),
            ),
            quantity_kwh=payload["quantity"],
            unit=payload["unit"],
            unit_price_chf=payload["unit_price"],
            total_chf=payload["total"],
            sort_order=_build_sort_order(tariff),
        ))
    lang = zev.invoice_language or "de"
    for line in charge_lines:
        description = line.charge.description
        if line.shared:
            marker = DESCRIPTION_TRANSLATIONS.get(lang, DESCRIPTION_TRANSLATIONS["de"])["charge_shared"]
            description = f"{description} ({marker})"
        items.append(InvoiceItem(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.FEE,
            tariff_category=TariffCategory.OTHER,
            description=description,
            quantity_kwh=Decimal("1"),
            unit="flat",
            unit_price_chf=line.total_chf,
            total_chf=line.total_chf,
            sort_order=CHARGE_SORT_ORDER,
        ))
    InvoiceItem.objects.bulk_create(items)
    record_invoice_evidence(invoice, dynamic_tariffs)
    settle_regeneration(
        zev=zev,
        doomed_invoice_ids=doomed_invoice_ids,
        new_invoice=invoice,
    )
    # Replaced drafts release their credit applications before the new invoice uses them.
    apply_open_credits(invoice)

    logger.info("Generated invoice %s for %s: %s CHF", invoice_number, participant.full_name, total_chf)
    return invoice


class BulkGenerationResult(NamedTuple):
    """Outcome of a ZEV-wide invoice run: the invoices generated plus one
    entry per participant whose invoice failed."""

    invoices: list[Invoice]
    failures: list[dict]


def generate_invoices_for_zev(zev: Zev, period_start: date, period_end: date) -> BulkGenerationResult:
    """Generate invoices for ALL active participants in a ZEV.

    Failures are isolated per participant (see ADR 0011) and returned in
    ``failures`` as ``{"participant_id": ..., "participant_name": ..., "error": ...}``.
    A failure in the once-per-batch shared setup is reported as one such
    entry per participant, so the task's FAILED audit event is still written.
    """
    participants = list(active_during(
        zev.participants,
        period_start,
        period_end,
    ))
    if not participants:
        return BulkGenerationResult([], [])
    weight_windows = [
        (p.valid_from, p.valid_to, p.allocation_weight) for p in participants
    ]
    # Shared setup is built once per ZEV-period. If it fails, nobody in the
    # batch can be billed — report that once per participant so the caller
    # and the audit trail see the same shape as N individual failures
    # (ADR 0011), instead of letting the exception escape the batch.
    try:
        generation_context = InvoiceGenerationContext.build(
            zev, period_start, period_end, windows=weight_windows,
        )
    except SoftTimeLimitExceeded:
        raise
    except Exception as exc:
        logger.exception(
            "Shared invoice context build failed for ZEV %s, %s to %s",
            zev.pk, period_start, period_end,
        )
        failures = [{
            "participant_id": str(participant.id),
            "participant_name": participant.full_name,
            "error": str(exc),
        } for participant in participants]
        return BulkGenerationResult([], failures)
    invoices = []
    failures = []
    for participant in participants:
        try:
            invoices.append(generate_invoice(
                participant, period_start, period_end,
                generation_context=generation_context,
            ))
        except SoftTimeLimitExceeded:
            # A soft time limit must abort the whole run, not be recorded as one
            # participant's failure; swallowing it would let the loop run into the
            # hard limit and drop the audit event entirely.
            raise
        except Exception as exc:
            logger.exception("Invoice generation failed for participant %s", participant.full_name)
            failure = {
                "participant_id": str(participant.id),
                "participant_name": participant.full_name,
                "error": str(exc),
            }
            if isinstance(exc, DynamicTariffError):
                failure.update(exc.as_dict())
            failures.append(failure)
    return BulkGenerationResult(invoices, failures)
