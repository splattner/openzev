"""
Invoice calculation engine for openZEV.

Algorithm:
1. Collect participant IN readings and participant OUT production readings in period.
2. For each timestamp, compute ZEV total consumption and production.
3. Allocate local energy per timestamp (not only per-period) using participant share of that timestamp.
4. Price local/grid energy consumption and producer compensation per timestamp (HT/NT aware).
5. Build invoice totals and line items.
"""
import logging
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from itertools import chain
from typing import NamedTuple
from uuid import UUID

from django.db import models, transaction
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
)
from allocation.split import split_consumption, split_production
from allocation.validity import (
    DateWindow,
    active_during,
    civil_date,
    date_in_window,
    date_windows_overlap,
    period_end_exclusive_dt,
    period_start_dt,
    period_window,
    wall_clock,
)
from allocation.windows import AssignmentWindows
from config.job_alerts import mark_job_failed
from config.logging import Event
from zev.locks import lock_billing_inputs, lock_participant_links, lock_zev_key_share
from zev.models import AllocationMode, Zev, Participant, MeteringPoint, MeteringPointAssignment, VatMode
from tariffs.dynamic import protocol
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.evidence import fetch_sources, record_invoice_evidence
from tariffs.models import (
    ENERGY_BILLING_MODES, BillingMode, EnergyType, FeedInPricingMode, SplitKey, Tariff, TariffCategory, TariffPeriod,
    lock_tariff_writes,
)
from tariffs.periods import resolve_band
from tariffs.pricing import (
    DynamicSeries,
    OverlappingPriceIntervals,
    QuarterlyRmpMissing,
    bears_input_vat,
    fixed_share_inputs,
    fixed_share_price,
    floored,
    invoice_vat_rate,
    is_active,
    is_active_during,
    percentage_base,
    price_at,
    with_input_vat,
)
from metering.models import READING_DURATIONS, MeterReading, ReadingDirection, ReadingResolution
from .demand import DemandError, demand_item, lock_demand_inputs, plans_for_period
from .band_labels import band_description, translations_for as band_translations_for
from .document_parties import build_issuer, build_recipient
from .charges import CHARGE_SORT_ORDER, ChargeLine, charge_lines_by_participant
from .models import Invoice, InvoiceItem, InvoiceStatus
from .payment_reference import create_invoice_with_reference
from .overlap import first_replacement_blocker, load_overlaps, replacement_blockers, spans_cover
from .pricing import (
    PRODUCER_CREDIT_BUCKETS,
    BillableReading,
    ChargeAmount,
    EnergyRate,
    FeedInRates,
    FixedFee,
    PercentageRate,
    TariffTreatment,
    price_invoice,
)
from .tariff_pricing import fixed_share_label
from .rounding import rounding_step
from .workflow import apply_open_credits
from .reading_impact import settle_regeneration

logger = logging.getLogger(__name__)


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

    def issuer(self, zev: Zev) -> dict:
        if self._issuer is None:
            self._issuer = build_issuer(zev, self.scope[2])
        return self._issuer

    def charge_lines(self, zev: Zev, participant_id: UUID) -> list[ChargeLine]:
        if self._charge_lines is None:
            _zev_id, period_start, period_end = self.scope
            self._charge_lines = charge_lines_by_participant(zev, period_start, period_end)
        return self._charge_lines.get(participant_id, [])

    def charge_amounts(self, zev: Zev, participant_id: UUID) -> Iterator[ChargeAmount]:
        # Defer the first batch snapshot until after tariff pricing.
        for line in self.charge_lines(zev, participant_id):
            yield ChargeAmount(line.total_chf, line.pass_through)

    def dynamic_series(self, source_id: UUID) -> DynamicSeries:
        series = self._dynamic_series_cache.get(source_id)
        if series is None:
            _zev_id, period_start, period_end = self.scope
            start, end = period_window(period_start, period_end)
            series = self._dynamic_series_cache[source_id] = DynamicSeries.load(
                source_id, start=start, end=end
            )
        return series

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
    """Personal and community reading streams with physical totals and daily weights.

    ZEV-wide assignment windows distinguish gaps from readings assigned to
    another participant. Monthly fee denominators depend on tariff validity
    and stay in InvoiceGenerationContext.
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

    One assignment must match the period, holder and mode filters.
    Each reading is still checked on its civil date (§7.3).

    Bidirectional points appear in both the consumption and production sets,
    which is how a single meter can feed the pool and draw from it.
    """
    assignments = MeteringPointAssignment.objects.filter(
        metering_point_id=models.OuterRef("pk"),
    ).active_during(period_start, period_end)
    if participant is not None:
        assignments = assignments.filter(participant=participant)
    if allocation_mode is not None:
        assignments = assignments.filter(allocation_mode=allocation_mode)
    return MeteringPoint.objects.filter(
        models.Exists(assignments), zev=zev, meter_type__in=meter_types,
    )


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
    rows = readings.order_by("timestamp").values_list(
        Cast("id", models.TextField()), "timestamp",
        Cast("metering_point_id", models.TextField()), "energy_kwh", "resolution",
    ).iterator()
    with closing(rows):
        for reading_id, ts, point, energy_kwh, reading_resolution in rows:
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
        assignment_windows=AssignmentWindows.for_zev(zev, period_start, period_end),
    )


@dataclass
class _ReadingGap:
    count: int = 0


@dataclass
class _ReadingGaps:
    personal_consumption: _ReadingGap = field(default_factory=_ReadingGap)
    personal_production: _ReadingGap = field(default_factory=_ReadingGap)
    community_consumption: _ReadingGap = field(default_factory=_ReadingGap)
    community_production: _ReadingGap = field(default_factory=_ReadingGap)


def _billable_readings(
    participant: Participant, readings: PeriodReadings, gaps: _ReadingGaps,
) -> Iterator[BillableReading]:
    """Resolve the four reading sets in the order used to accumulate invoice items."""
    # A meter that switches modes can return the same gap in both queries.
    personal_gap_ids: set[str] = set()
    share_by_date = {
        day: participant.allocation_weight / weight_sum
        for day, weight_sum in readings.weight_sum_by_date.items()
        if weight_sum and date_in_window(day, participant.valid_from, participant.valid_to)
    }

    for queryset, is_production, is_community, gap in (
        (readings.participant_consumption, False, False, gaps.personal_consumption),
        (readings.participant_production, True, False, gaps.personal_production),
        (readings.community_consumption, False, True, gaps.community_consumption),
        (readings.community_production, True, True, gaps.community_production),
    ):
        with closing(_reading_rows(queryset, readings.assignment_windows)) as rows:
            for reading_id, ts, day, assignment, kwh, reading_resolution in rows:
                if assignment is None:
                    if is_community and reading_id in personal_gap_ids:
                        continue
                    if not is_community:
                        personal_gap_ids.add(reading_id)
                    gap.count += 1
                elif is_community:
                    share = share_by_date.get(day)
                    if assignment.allocation_mode == AllocationMode.COMMUNITY and share is not None:
                        yield BillableReading(ts, day, kwh, is_production, reading_resolution, share)
                elif assignment.allocation_mode == AllocationMode.PERSONAL and assignment.holder_id == participant.id:
                    yield BillableReading(
                        ts, day, kwh, is_production, reading_resolution, assignment_id=assignment.assignment_id,
                    )


class InvoiceParticipantUnavailable(ValueError):
    def as_dict(self):
        return {"code": "already_anonymized", "error": str(self)}


def require_invoice_recipient(participant_id, *, preview=False):
    # Even a stale batch or replacement must recheck the marker under lock.
    # A calculation preview is read-only and does not reserve the participant.
    rows = Participant.objects.filter(pk=participant_id, anonymized_at__isnull=True)
    if not preview:
        # Exclude the manager's party join so other memberships can be billed concurrently.
        rows = rows.select_related(None).select_for_update()
    if not rows.exists():
        raise InvoiceParticipantUnavailable("A removed or anonymised participant cannot receive new invoices.")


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
            **({"source_id": str(self.source_id)} if self.source_id else {}),
        }


class MissingPercentageGridBaseError(DynamicTariffError):
    code = "missing_percentage_grid_base"
    requirement = "a priced grid tariff"

    def __init__(self, *, tariff: Tariff, missing_at: datetime):
        self.missing_at = missing_at
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" needs {self.requirement} at {missing_at.isoformat()}.'
        ))

    def as_dict(self) -> dict:
        return {**super().as_dict(), "missing_at": self.missing_at.isoformat()}


class MissingFeedInGridBaseError(MissingPercentageGridBaseError):
    code = "missing_feed_in_grid_base"
    requirement = "a priced grid tariff for exports"


class FixedShareInputError(DynamicTariffError):
    def __init__(self, tariff: Tariff, code: str, missing_at: datetime):
        self.code = code
        self.missing_at = missing_at
        reason = {
            "fixed_share_grid_missing": "Price every active direct grid component.",
            "fixed_share_add_on_missing": "Price every active feed-in add-on or exclude supplements.",
            "fixed_share_feed_in_missing": "Configure one priced feed-in base.",
            "fixed_share_feed_in_overlap": "Keep one feed-in base and mark eligible supplements as add-ons.",
            "fixed_share_local_overlap": "End overlapping local energy tariffs.",
        }[code]
        super().__init__(tariff=tariff, message=f'"{tariff.name}" at {missing_at.isoformat()}: {reason}')

    def as_dict(self):
        return {**super().as_dict(), "missing_at": self.missing_at.isoformat()}


class PremiumBaseOverlapError(DynamicTariffError):
    code = "premium_base_overlap"

    def __init__(self, *, tariff: Tariff, other: Tariff, overlap_from: date):
        self.other_name = other.name
        self.overlap_from = overlap_from
        super().__init__(tariff=tariff, message=(
            f'Base feed-in tariffs "{tariff.name}" and "{other.name}" overlap from {overlap_from}. '
            "Change their validity dates."
        ))

    def as_dict(self) -> dict:
        return {**super().as_dict(), "other_name": self.other_name, "overlap_from": self.overlap_from.isoformat()}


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


class MarketBillingUnavailableError(DynamicTariffError):
    code = protocol.BFE_BILLING_CODE


class PremiumReadingResolutionError(DynamicTariffError):
    code = "premium_reading_resolution"


class PremiumSettlementRequiredError(DynamicTariffError):
    code = "premium_settlement_required"


class QuarterlyRmpMissingError(DynamicTariffError):
    """A premium needs BFE's reference price for the whole quarter; never assume none."""

    code = "quarterly_rmp_missing"
    source_field = "rmp_source_id"

    def __init__(self, *, tariff: Tariff, missing_at: datetime):
        self.missing_at = missing_at
        super().__init__(tariff=tariff, message=(
            f'"{tariff.name}" has no BFE reference price for the quarter containing '
            f"{missing_at.isoformat()}. Check publication and refresh the reference source."
        ))

    def as_dict(self) -> dict:
        return {**super().as_dict(), "missing_at": self.missing_at.isoformat()}


def _validate_dynamic_tariff(tariff):
    if (
        not protocol.BFE_MARKET_BILLING_RELEASED
        and tariff.dynamic_source.api_version == DynamicApiVersion.BFE_MARKET_PRICE
    ):
        raise MarketBillingUnavailableError(tariff=tariff, message=protocol.BFE_BILLING_MESSAGE)
    errors = tariff._dynamic_source_errors() | tariff._feed_in_premium_errors()
    if "feed_in_settlement_confirmed" in errors:
        raise PremiumSettlementRequiredError(
            tariff=tariff, message=errors["feed_in_settlement_confirmed"].messages[0],
        )
    if errors:
        raise DynamicTariffError(
            tariff=tariff,
            message=" ".join(message for error in errors.values() for message in error.messages),
        )


def _validate_premium_inputs(tariff, tariffs, period_start, period_end, resolutions):
    if tariff.feed_in_pricing_mode != FeedInPricingMode.STATUTORY_PREMIUM:
        return
    start = max(period_start, tariff.valid_from)
    end = min(period_end, tariff.valid_to or period_end)
    # Saved tariffs can predate the base overlap guard.
    for other in tariffs:
        if other.pk != tariff.pk and other.is_feed_in_base() and is_active_during(other, start, end):
            raise PremiumBaseOverlapError(tariff=tariff, other=other, overlap_from=max(start, other.valid_from))
    if resolutions <= {ReadingResolution.FIFTEEN_MIN}:
        return
    if (start, end) != (period_start, period_end):
        readings = community_allocation_readings(tariff.zev_id, *period_window(start, end))
        if not readings.exclude(resolution=ReadingResolution.FIFTEEN_MIN).exists():
            return
    raise PremiumReadingResolutionError(
        tariff=tariff, message=f'"{tariff.name}": premium billing requires 15-minute readings.',
    )


def _validate_billing_readings(zev, period_start, period_end, dynamic_tariffs, tariffs):
    """The exact-timestamp split requires one supported resolution in the pool."""
    readings = community_allocation_readings(zev, *period_window(period_start, period_end))
    resolutions = set(readings.order_by().values_list("resolution", flat=True).distinct())
    unsupported = resolutions.difference(ReadingResolution.values)
    if unsupported:
        labels = ", ".join(label or "(empty)" for label in sorted(unsupported))
        raise AllocationError(f"Unsupported reading resolutions ({labels}).")
    # Premium errors take precedence over mixed intervals.
    for tariff in dynamic_tariffs:
        _validate_dynamic_tariff(tariff)
        _validate_premium_inputs(tariff, tariffs, period_start, period_end, resolutions)

    if len(resolutions) > 1:
        raise AllocationError(
            f"Mixed reading resolutions ({', '.join(sorted(resolutions))}). "
            "Use one interval for all consumption and production readings."
        )


def _dynamic_price_at(tariff, ts, series, rmp_series=None) -> Decimal:
    try:
        price, _ = price_at(tariff, ts, series=series, rmp_series=rmp_series)
    except QuarterlyRmpMissing as exc:
        raise QuarterlyRmpMissingError(tariff=tariff, missing_at=ts) from exc
    if price is None:
        raise DynamicPriceGapError(tariff=tariff, missing_at=ts)
    return price


def _dynamic_price_for_reading(
    tariff: Tariff, ts: datetime, reading_resolution: str, series: DynamicSeries,
    rmp_series: DynamicSeries | None, billing_end: datetime,
) -> Decimal:
    if tariff.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM:
        return _dynamic_price_at(tariff, ts, series, rmp_series)

    duration = READING_DURATIONS.get(reading_resolution)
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
    # Skip blocked recipients. Their readings still contribute to the pool.
    overlaps = load_overlaps(Invoice.objects.filter(zev=zev), period_start, period_end)
    blocked = {i.participant_id for i, _ in replacement_blockers(overlaps, period_start, period_end)}
    participants = zev.participants.for_billing_period(period_start, period_end)
    participant_rows = [
        row for row in participants.values_list("id", "valid_from", "valid_to", "allocation_weight")
        if row[0] not in blocked
    ]
    if not participant_rows:
        return {}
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

    zero = Decimal("0")
    for kind in (CONSUMPTION, PRODUCTION):
        readings = community_allocation_readings(zev, start, end, kind=kind)
        with closing(_reading_rows(readings, windows)) as rows:
            for _id, ts, day, assignment, kwh, resolution in rows:
                if assignment is None or kwh <= 0:
                    continue
                if assignment.allocation_mode == AllocationMode.PERSONAL:
                    if assignment.holder_id not in participant_ids:
                        continue
                elif assignment.allocation_mode == AllocationMode.COMMUNITY:
                    # A positive daily weight sum guarantees at least one positive share.
                    if day not in weight_sums:
                        continue
                else:
                    continue

                # Pricing uses the unrounded split. Even equal physical totals
                # can leave a positive Decimal remainder on the grid side (ADR 0013).
                required = requirements.setdefault((ts, resolution), set())
                consumed = consumption.get(ts, zero)
                produced = production.get(ts, zero)
                if kind == CONSUMPTION:
                    local, grid = split_consumption(kwh, consumed, produced)
                    if grid > 0:
                        required.add(EnergyType.GRID)
                else:
                    local, exported = split_production(kwh, produced, consumed)
                    if exported > 0:
                        required.add(EnergyType.FEED_IN)
                if local > 0:
                    required.add(EnergyType.LOCAL)

    return requirements


class DemandBillingError(DynamicTariffError):
    def __init__(self, cause):
        self.code = cause.code
        self.details = cause.details()
        self.tariff_id = cause.tariff.pk if cause.tariff else None
        self.tariff_name = cause.tariff.name if cause.tariff else ""
        self.source_id = None
        ValueError.__init__(self, "Review monthly connection demand before generation.")

    def as_dict(self):
        return {"code": self.code, "error": str(self), **self.details}


def _demand_plans(zev, tariffs, start, end, cache=None):
    try:
        return list(plans_for_period(zev, tariffs, start, end, cache=cache))
    except DemandError as exc:
        raise DemandBillingError(exc) from exc


def preflight_invoice_generation(zev, period_start, period_end):
    """Refuse known metering or pricing failures before queueing a batch.

    Check only intervals the batch can price. Readiness covers the full window.
    The worker rechecks under source locks because prices can change in the queue.
    """
    tariffs = list(active_during(
        Tariff.objects.filter(zev=zev), period_start, period_end,
    ).select_related("dynamic_source", "rmp_source").prefetch_related("periods"))
    dynamic_tariffs = [tariff for tariff in tariffs if tariff.dynamic_source_id]
    _validate_billing_readings(zev, period_start, period_end, dynamic_tariffs, tariffs)
    _demand_plans(zev, tariffs, period_start, period_end)
    if not dynamic_tariffs and not any(t.billing_mode == BillingMode.FIXED_SHARE for t in tariffs):
        # Full static grid coverage needs no per-reading price checks.
        needs_grid = any(
            t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY and any(b.percentage for b in t.periods.all())
            for t in tariffs
        )
        grid_spans = (
            (t.valid_from, min(t.valid_to or period_end, period_end)) for t in tariffs
            if t.billing_mode == BillingMode.ENERGY and t.energy_type == EnergyType.GRID and t.periods.all()
        )
        if not needs_grid or spans_cover(grid_spans, period_start, period_end):
            return

    context = InvoiceGenerationContext(scope=(zev.pk, period_start, period_end), weight_windows=[], weight_sum_by_date={})
    resolver, *_ = pricing_inputs(zev, period_end, tariffs, context)
    requirements = _billable_energy_types_by_reading(zev, period_start, period_end)
    for (timestamp, resolution), energy_types in sorted(requirements.items()):
        # As in pricing, check the local part of a split before its grid remainder.
        for energy_type in (EnergyType.LOCAL, EnergyType.GRID, EnergyType.FEED_IN):
            if energy_type in energy_types:
                resolver.rates(energy_type, timestamp, civil_date(timestamp), reading_resolution=resolution)


class TariffResolver:
    """Answers "which tariffs apply on this day" without rescanning the list.

    The pricing loops ask that question once per reading, so the tariffs are
    bucketed by billing mode and energy type up front and the per-day validity
    filter is memoised. Only per-kWh modes are bucketed; fixed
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
        self._fixed_share_inputs_by_day: dict[date, tuple[Tariff, ...]] = {}
        self._tariffs = list(tariffs)
        self._bandless_feed_in: list[Tariff] = []
        for tariff in self._tariffs:
            if tariff.billing_mode in (BillingMode.ENERGY, BillingMode.FIXED_SHARE):
                self._energy.setdefault(tariff.energy_type, []).append(tariff)
            elif tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
                if tariff.periods.all():
                    self._percentage.setdefault(tariff.energy_type, []).append(tariff)
                elif tariff.energy_type == EnergyType.FEED_IN:
                    self._bandless_feed_in.append(tariff)
        self._banded = {t.pk for t in self._tariffs if t.periods.all()} if any(
            t.billing_mode == BillingMode.FIXED_SHARE for t in self._tariffs
        ) else set()
        self._feed_in_by_id = {t.pk: t for t in self._percentage.get(EnergyType.FEED_IN, [])}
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

    def has_feed_in_benchmark(self, day: date) -> bool:
        if any(is_active(t, day) for t in self._bandless_feed_in):
            return False
        return bool(self.energy(EnergyType.FEED_IN, day) or self.percentage(EnergyType.FEED_IN, day))

    def has_energy_price(self, energy_type: str, ts: datetime, day: date) -> bool:
        """A dynamic tariff or an applicable band, including a zero price."""
        return any(
            t.billing_mode == BillingMode.FIXED_SHARE or t.dynamic_source_id or self._band(t, ts) is not None
            for t in self.energy(energy_type, day)
        )

    def percentage_bands(self, energy_type: str, ts: datetime, day: date) -> list[tuple[Tariff, TariffPeriod]]:
        """Resolve non-zero bands for billing and preflight. A priced zero is a valid grid base."""
        bands = []
        for tariff in self.percentage(energy_type, day):
            band = self._band(tariff, ts)
            if band is not None and band.percentage:
                bands.append((tariff, band))
        if bands and not self.has_energy_price(EnergyType.GRID, ts, day):
            error = MissingFeedInGridBaseError if energy_type == EnergyType.FEED_IN else MissingPercentageGridBaseError
            raise error(tariff=bands[0][0], missing_at=ts)
        return bands

    def price_at(
        self, tariff: Tariff, ts: datetime, *, reading_resolution: str,
    ) -> tuple[Decimal, "TariffPeriod | None"]:
        """The price at ``ts``, and the band that set it for a static tariff.

        Dynamic prices cover the whole reading. Dynamic tariffs have no band to itemise.
        """
        if tariff.billing_mode == BillingMode.FIXED_SHARE:
            return self._fixed_share_price(tariff, ts, reading_resolution), None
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

    def _energy_rates(
        self, energy_type: str, ts: datetime, day: date, *, reading_resolution: str,
    ) -> tuple[EnergyRate, ...]:
        rates = []
        for tariff in self.energy(energy_type, day):
            price, period = self.price_at(tariff, ts, reading_resolution=reading_resolution)
            rates.append(EnergyRate(tariff.pk, price, period.pk if period is not None else None))
        return tuple(rates)

    def _grid_base(self, ts: datetime, day: date, resolution: str) -> tuple[Decimal, Decimal]:
        net = gross = Decimal("0")
        for component in self.energy(EnergyType.GRID, day):
            price, _ = self.price_at(component, ts, reading_resolution=resolution)
            net += price
            gross += with_input_vat(component, price, self.input_vat_rate)
        return net, gross

    def _fixed_share_inputs(self, tariff: Tariff, ts: datetime, day: date) -> tuple[Tariff, ...]:
        if day not in self._fixed_share_inputs_by_day:
            active = [t for t in self._tariffs if is_active(t, day)]
            inputs, problem = fixed_share_inputs(tariff, active, self._banded)
            if problem:
                raise FixedShareInputError(tariff, problem, ts)
            self._fixed_share_inputs_by_day[day] = inputs
        return self._fixed_share_inputs_by_day[day]

    def _fixed_share_price(self, tariff: Tariff, ts: datetime, resolution: str) -> Decimal:
        day = civil_date(ts)
        inputs = self._fixed_share_inputs(tariff, ts, day)
        net, gross = self._grid_base(ts, day, resolution)
        feed_in = Decimal("0")
        for component in inputs:
            if component.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
                feed_in += percentage_base(component, net, gross) * (self._band(component, ts).percentage / 100)
            else:
                price, _ = self.price_at(component, ts, reading_resolution=resolution)
                feed_in += price
        return fixed_share_price(tariff, percentage_base(tariff, net, gross), feed_in)

    def rates(
        self, energy_type: str, ts: datetime, day: date, *, reading_resolution: str,
    ) -> tuple[tuple[EnergyRate, ...], tuple[PercentageRate, ...]]:
        """Every per-kWh rate that prices ``energy_type`` at ``ts``, memoised.

        Returns energy and percentage rates with tariff and band IDs. A rate does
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
            for tariff in in_force[0]:
                if tariff.billing_mode == BillingMode.FIXED_SHARE:
                    in_force += (self._fixed_share_inputs(tariff, ts, day),)
            dynamic = any(tariff.dynamic_source_id for group in in_force for tariff in group)
            cache = {} if dynamic else self._rates_by_set.setdefault(in_force, {})
            self._rates_by_day[energy_type, day] = cache, dynamic
        key = (ts.astimezone(UTC), reading_resolution) if dynamic else _band_key(ts)
        if key in cache:
            return cache[key]
        energy = self._energy_rates(energy_type, ts, day, reading_resolution=reading_resolution)
        bands = self.percentage_bands(energy_type, ts, day)
        percentage = []
        if bands:
            net_base, gross_base = self._grid_base(ts, day, reading_resolution)
            # VAT-bearing lines use the net base because pricing adds VAT later.
            # Charges and credits under the same tariff use the same base.
            for tariff, period in bands:
                grid_base = percentage_base(tariff, net_base, gross_base)
                percentage.append(PercentageRate(
                    tariff.pk, grid_base * (period.percentage / Decimal("100")), grid_base, period.pk,
                ))
        rates = cache[key] = (energy, tuple(percentage))
        return rates

    def feed_in_rates(
        self, ts: datetime, day: date, *, reading_resolution: str, required: bool,
    ) -> FeedInRates | None:
        """Resolve export lines and the optional local-sale benchmark together."""
        try:
            energy, percentage = self.rates(EnergyType.FEED_IN, ts, day, reading_resolution=reading_resolution)
        except DynamicTariffError:
            if required:
                raise
            return None

        # A configured 0% band counts even though rates() omits it.
        if not self.has_feed_in_benchmark(day):
            return FeedInRates(energy, percentage, None)
        benchmark = sum((rate.price for rate in energy), Decimal("0"))
        for rate in percentage:
            price = rate.effective_price
            # A negative export rate becomes a positive charge on the invoice.
            if price < 0:
                price = with_input_vat(self._feed_in_by_id[rate.tariff_id], price, self.input_vat_rate)
            benchmark += price
        return FeedInRates(energy, percentage, benchmark)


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


def _month_start(day: date) -> date:
    return date(day.year, day.month, 1)


def _next_month(day: date) -> date:
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


def _last_overlapping_window(windows: list[tuple], month_start: date, month_end: date):
    """The window that owns one metering point's fee for a month.

    ``windows`` is ``(valid_from, valid_to, allocation_mode, participant_id)``
    for a single metering point; ``month_start``/``month_end`` are the part of
    the calendar month actually billed (already clamped to the tariff/period
    overlap).  Returns ``(valid_from, mode, participant_id)`` of the window
    with the latest ``valid_from`` among those overlapping that range, or
    ``None`` if none overlaps it.

    At most one assignment can cover a meter on any date, so "last to
    start" is unambiguous. This is the tie-break that keeps the personal
    and community per-metering-point counts disjoint when a mode switch — or
    a holder change — falls inside a month: the last window to start owns
    the whole month, billed on whichever side it names.  §4.6.1 already
    commits to a tie-break of this shape — months are never prorated, so one
    side always gets the full month.
    """
    best: tuple[date, object, object] | None = None
    for valid_from, valid_to, mode, participant_id in windows:
        if not date_windows_overlap(valid_from, valid_to, month_start, month_end):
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
    for _month, month_start, month_end in months_between(overlap_start, overlap_end):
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
    for month, month_start, month_end in months_between(overlap_start, overlap_end):
        count = sum(
            1
            for _mp_id, windows in windows_by_mp.items()
            if (owner := _last_overlapping_window(windows, month_start, month_end)) is not None
            and owner[1] == AllocationMode.COMMUNITY
        )
        if count:
            counts[month] = count

    return counts


def months_between(overlap_start: date, overlap_end: date):
    """Yield ``(month, billed_from, billed_to)`` across ``overlap_start``..``overlap_end``.

    ``month`` is the first of the month and identifies it; the other two are
    clamped to the part of it actually covered, which is what membership is
    tested against.
    """
    if overlap_start > overlap_end:
        return

    cursor = _month_start(overlap_start)
    last_month = _month_start(overlap_end)
    while cursor < last_month:
        next_month = _next_month(cursor)
        yield cursor, max(cursor, overlap_start), next_month - timedelta(days=1)
        cursor = next_month
    yield cursor, max(cursor, overlap_start), overlap_end


def _billable_months(tariff: Tariff, period_start: date, period_end: date):
    """Yield ``(month, billed_from, billed_to)`` for each month the fee covers.

    Check eligibility only on days covered by both the invoice period and
    the tariff version. Partial months still count in full.
    """
    yield from months_between(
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
            if date_windows_overlap(valid_from, valid_to, billed_from, billed_to)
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
        zev.participants.for_billing_period(period_start, period_end, include_archived=True)
        .values_list("valid_from", "valid_to", "allocation_weight")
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
        else months_between(period_start, period_end)
    )

    sums: dict[date, Decimal] = {}
    for month, billed_from, billed_to in months:
        total = sum(
            (weight for valid_from, valid_to, weight in windows
             if date_windows_overlap(valid_from, valid_to, billed_from, billed_to)),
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
    for day in DateWindow(period_start, period_end).days():
        total = sum(
            (weight for valid_from, valid_to, weight in windows
             if date_in_window(day, valid_from, valid_to)),
            Decimal("0"),
        )
        if total > 0:
            sums[day] = total

    return sums


_SHARED_BILLING_MODES = {BillingMode.SHARED_MONTHLY_FEE, BillingMode.SHARED_YEARLY_FEE}


def _get_item_type(tariff: Tariff) -> str:
    if tariff.billing_mode == BillingMode.DEMAND:
        return InvoiceItem.ItemType.DEMAND
    if tariff.billing_mode not in ENERGY_BILLING_MODES:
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
        "local_purchase": "Lokaler Bezug",
        "local_sale": "Lokaler Verkauf",
        "dynamic_effective_rate": "verbrauchsgewichteter dynamischer Durchschnittspreis",
        "pct_average_prefix": "Ø",
    },
    "fr": {
        "yearly_fee_sg": "mensualité de la redevance annuelle",
        "yearly_fee_pl": "mensualités de la redevance annuelle",
        "mp_yearly_sg": "mensualité par point de mesure",
        "mp_yearly_pl": "mensualités par point de mesure",
        "mp_monthly_sg": "point de mesure × mois",
        "mp_monthly_pl": "point de mesure × mois",
        "monthly_sg": "mois",
        "monthly_pl": "mois",
        "shared_monthly_sg": "mois, quote-part des frais communs",
        "shared_monthly_pl": "mois, quote-part des frais communs",
        "shared_yearly_sg": "mensualité de la redevance annuelle, quote-part des frais communs",
        "shared_yearly_pl": "mensualités de la redevance annuelle, quote-part des frais communs",
        "pct_of": "de CHF",
        "community_marker": "Part communautaire",
        "local_purchase": "Achat local",
        "local_sale": "Vente locale",
        "dynamic_effective_rate": "prix dynamique moyen pondéré par la consommation",
        "pct_average_prefix": "Ø",
    },
    "it": {
        "yearly_fee_sg": "rata mensile della tariffa annuale",
        "yearly_fee_pl": "rate mensili della tariffa annuale",
        "mp_yearly_sg": "rata mensile per un punto di misura",
        "mp_yearly_pl": "rate mensili complessive per i punti di misura",
        "mp_monthly_sg": "mensilità per un punto di misura",
        "mp_monthly_pl": "mensilità complessive per i punti di misura",
        "monthly_sg": "mese",
        "monthly_pl": "mesi",
        "shared_monthly_sg": "mese, quota dei costi comuni",
        "shared_monthly_pl": "mesi, quota dei costi comuni",
        "shared_yearly_sg": "rata mensile della tariffa annuale, quota dei costi comuni",
        "shared_yearly_pl": "rate mensili della tariffa annuale, quota dei costi comuni",
        "pct_of": "di CHF",
        "community_marker": "Quota comunitaria",
        "local_purchase": "Acquisto locale",
        "local_sale": "Vendita locale",
        "dynamic_effective_rate": "prezzo dinamico medio ponderato per il consumo",
        "pct_average_prefix": "Ø",
    },
    "en": {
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
        "local_purchase": "Local purchase",
        "local_sale": "Local sale",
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

    if tariff.billing_mode == BillingMode.FIXED_SHARE:
        direction = t["local_sale" if bucket in PRODUCER_CREDIT_BUCKETS else "local_purchase"]
        named = f"{tariff.name} – {direction} · {fixed_share_label(tariff, lang, invoice=True)}"
        return f"{named} ({marker})" if community else named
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
        BillingMode.FIXED_SHARE: 1,
        BillingMode.MONTHLY_FEE: 2,
        BillingMode.YEARLY_FEE: 3,
        BillingMode.PER_METERING_POINT_MONTHLY_FEE: 4,
        BillingMode.PER_METERING_POINT_YEARLY_FEE: 5,
        BillingMode.SHARED_MONTHLY_FEE: 6,
        BillingMode.SHARED_YEARLY_FEE: 7,
    }.get(tariff.billing_mode, 9)
    return category_rank + energy_rank + mode_rank


def _price_fixed_fees(
    participant, tariffs, period_start, period_end,
    *,
    generation_context: InvoiceGenerationContext,
) -> Iterator[FixedFee]:
    """Bill whole months, with yearly prices divided by twelve.

    The last assignment in a month determines who pays each meter fee.
    Community meters always use allocation weights. Only shared fees use
    the tariff's split key. Cache monthly denominators per tariff.
    """
    def member_months_for(tariff: Tariff) -> Iterator[date]:
        for month, billed_from, billed_to in _billable_months(tariff, period_start, period_end):
            if is_active_during(participant, billed_from, billed_to):
                yield month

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
        if tariff.billing_mode in ENERGY_BILLING_MODES or tariff.billing_mode == BillingMode.DEMAND:
            continue
        if not is_active_during(tariff, period_start, period_end):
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
            quantity = Decimal(_count_billable_metering_points_by_month(
                participant, tariff, period_start, period_end))
            if quantity > 0:
                yield FixedFee(tariff.pk, quantity, quantity * unit_price)

            community_counts = _count_community_metering_points_by_month(
                participant.zev, tariff, period_start, period_end)
            if community_counts:
                weight_sums = weight_sums_for(tariff)
                shared_total = Decimal("0")
                shared_months = 0
                for month in member_months_for(tariff):
                    count = community_counts.get(month)
                    denominator = weight_sums.get(month)
                    if not count or not denominator:
                        continue
                    shared_total += unit_price * Decimal(count) * participant.allocation_weight / denominator
                    shared_months += 1
                if shared_months > 0 and not _is_zero_chf(shared_total):
                    yield FixedFee(tariff.pk, Decimal(shared_months), shared_total, bucket="shared")
            continue

        if shared:
            if tariff.split_key == SplitKey.WEIGHT:
                shares = weight_sums_for(tariff)
                numerator = participant.allocation_weight
            else:
                shares = participant_counts_for(tariff)
                numerator = Decimal("1")
            total = Decimal("0")
            charged_months = 0
            for month in member_months_for(tariff):
                denominator = shares.get(month)
                if not denominator:
                    continue
                total += unit_price * numerator / denominator
                charged_months += 1
            # Omit zero shares. A plain fee of CHF 0.00 keeps its line.
            if charged_months == 0 or _is_zero_chf(total):
                continue
            quantity = Decimal(charged_months)
        else:
            quantity = Decimal(sum(1 for _ in member_months_for(tariff)))
            if not quantity:
                continue
            total = quantity * unit_price

        yield FixedFee(tariff.pk, quantity, total)


def _is_zero_chf(total: Decimal) -> bool:
    """Whether ``total`` renders as CHF 0.00 under §5 rounding."""
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == 0


def pricing_inputs(zev, period_end, tariffs_list, generation_context, *, resolver=TariffResolver):
    """Apply one period-end VAT policy and tariff treatment to generation and replay."""
    gross_rate = invoice_vat_rate(period_end) if zev.vat_mode == VatMode.INCLUSIVE else None
    vat_rate = invoice_vat_rate(period_end) if zev.vat_mode == VatMode.REGISTERED else None
    rates = resolver(tariffs_list, generation_context, input_vat_rate=gross_rate or Decimal("0"))
    treatments = {
        tariff.pk: TariffTreatment(
            bears_input_vat=bears_input_vat(tariff),
            is_feed_in=_get_item_type(tariff) == InvoiceItem.ItemType.FEED_IN,
            is_percentage=tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY,
            itemize_bands=zev.itemize_tariff_bands and len(tariff.periods.all()) > 1,
        )
        for tariff in tariffs_list
    }
    return rates, treatments, gross_rate, vat_rate


def lock_invoice_generation(zev_id: UUID, participant_id: UUID) -> None:
    """Take the same locks for generation and replacement before touching invoices (ADR 0038)."""
    # Link changes must wait before locking the ZEV row needed for numbering.
    lock_participant_links(zev_id, shared=True)
    lock_zev_key_share(zev_id)
    require_invoice_recipient(participant_id)
    lock_billing_inputs(zev_id)


@transaction.atomic
def generate_invoice(
    participant: Participant,
    period_start: date,
    period_end: date,
    generation_context: InvoiceGenerationContext | None = None,
    *,
    preview: bool = False,
    demand_cache=None,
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
    if generation_context is not None:
        generation_context.validate_for(participant, period_start, period_end)
    if preview:
        lock_zev_key_share(participant.zev_id)
        require_invoice_recipient(participant.pk, preview=True)
        # Price the same readings whose intervals the preview validates.
        lock_billing_inputs(participant.zev_id)
    else:
        lock_invoice_generation(participant.zev_id, participant.pk)
    zev = participant.zev
    lock_tariff_writes(zev.pk, key_share_held=True)
    doomed_invoice_ids = [] if preview else _replaceable_overlapping_invoice_ids(participant, period_start, period_end)
    if generation_context is None:
        generation_context = InvoiceGenerationContext.build(
            zev, period_start, period_end,
        )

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
    # Imports can commit between batch participants. Recheck under each invoice's lock.
    _validate_billing_readings(zev, period_start, period_end, dynamic_tariffs, tariffs_list)
    demand_items = [
        item for tariff, plan in _demand_plans(zev, tariffs_list, period_start, period_end, demand_cache)
        if (item := demand_item(tariff, plan, participant.pk, zev.invoice_language)) is not None
    ]
    readings = _gather_period_readings(
        participant, period_start, period_end, generation_context=generation_context,
    )
    # A previous participant may have rolled back, or maintenance may have run
    # between invoices. Never reuse prices after releasing their source locks.
    generation_context._dynamic_series_cache.clear()
    rates, treatments, gross_rate, vat_rate = pricing_inputs(zev, period_end, tariffs_list, generation_context)
    gaps = _ReadingGaps()
    # A failed price lookup must close open PostgreSQL cursors before the
    # surrounding atomic block rolls back their savepoint.
    with closing(_billable_readings(participant, readings, gaps)) as billable_readings:
        priced = price_invoice(
            billable_readings,
            consumption_by_ts=readings.zev_consumption_by_ts,
            production_by_ts=readings.zev_production_by_ts,
            rates=rates,
            tariffs=treatments,
            fixed_fees=_price_fixed_fees(
                participant, tariffs_list, period_start, period_end, generation_context=generation_context,
            ),
            charges=chain(
                generation_context.charge_amounts(zev, participant.pk),
                (ChargeAmount(item.total_chf, embedded_vat=Decimal(item.demand_evidence["embedded_vat"]))
                 for item in demand_items),
            ),
            gross_rate=gross_rate,
            vat_rate=vat_rate,
            rounding_step=rounding_step(zev),
        )
    if (
        gaps.personal_consumption.count or gaps.personal_production.count
        or gaps.community_consumption.count or gaps.community_production.count
    ):
        logger.warning(Event.ASSIGNMENT_GAPS, extra={
            "zev_id": zev.pk,
            "personal_consumption": gaps.personal_consumption.count,
            "personal_production": gaps.personal_production.count,
            "community_consumption": gaps.community_consumption.count,
            "community_production": gaps.community_production.count,
        })

    today = timezone.localdate()
    invoice_values = dict(
        zev=zev,
        participant=participant,
        period_start=period_start,
        period_end=period_end,
        status=InvoiceStatus.DRAFT,
        invoice_date=today,
        due_date=today + timedelta(days=zev.payment_term_days),
        issuer=generation_context.issuer(zev),
        recipient=build_recipient(participant),
        **priced.totals._asdict(),
    )
    if preview:
        return Invoice(**invoice_values)
    invoice_number = zev.next_invoice_number()
    # The batch cached its issuer before next_invoice_number refreshed the locked bank settings.
    invoice_values["issuer"] = {**invoice_values["issuer"], "iban": zev.bank_iban, "bank_name": zev.bank_name}
    invoice = create_invoice_with_reference(invoice_number=invoice_number, **invoice_values)
    tariffs_by_id = {tariff.pk: tariff for tariff in tariffs_list}
    bands_by_id = {
        band.pk: band
        for tariff in tariffs_list if treatments[tariff.pk].itemize_bands
        for band in tariff.periods.all()
    }
    items = []
    lang = zev.invoice_language or "de"
    for line in sorted(priced.lines, key=lambda line: (
        _build_sort_order(tariffs_by_id[line.tariff_id]), tariffs_by_id[line.tariff_id].name.lower(),
    )):
        tariff = tariffs_by_id[line.tariff_id]
        item_type = _get_item_type(tariff)
        items.append(InvoiceItem(
            invoice=invoice,
            item_type=item_type,
            is_local_sale=line.bucket in PRODUCER_CREDIT_BUCKETS if item_type == InvoiceItem.ItemType.LOCAL_ENERGY else None,
            tariff_category=tariff.category,
            description=_build_description(
                tariff, period_start, period_end, line.quantity, lang,
                base_rate=line.base_rate, bucket=line.bucket,
                period=bands_by_id.get(line.period_id),
                effective_percentage=line.effective_percentage,
            ),
            quantity_kwh=line.quantity,
            unit=line.unit,
            unit_price_chf=line.unit_price,
            total_chf=line.total,
            sort_order=_build_sort_order(tariff),
        ))
    for line in generation_context.charge_lines(zev, participant.pk):
        items.append(InvoiceItem(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.FEE,
            tariff_category=TariffCategory.OTHER,
            description=line.description(lang),
            quantity_kwh=Decimal("1"),
            unit="flat",
            unit_price_chf=line.total_chf,
            total_chf=line.total_chf,
            sort_order=CHARGE_SORT_ORDER,
            charge_revision=line.charge.billing_revision,
        ))
    for item in demand_items:
        item.invoice = invoice
    InvoiceItem.objects.bulk_create([*items, *demand_items])
    record_invoice_evidence(invoice, dynamic_tariffs)
    settle_regeneration(
        zev=zev,
        doomed_invoice_ids=doomed_invoice_ids,
        new_invoice=invoice,
    )
    # Replaced drafts release their credit applications before the new invoice uses them.
    apply_open_credits(invoice)

    logger.info(Event.INVOICE_GENERATED, extra={"invoice_id": invoice.pk, "zev_id": zev.pk})
    return invoice


class BulkGenerationResult(NamedTuple):
    """Outcome of a ZEV-wide invoice run: the invoices generated plus one
    entry per participant whose invoice failed."""

    invoices: list[Invoice]
    failures: list[dict]


def generate_invoices_for_zev(
    zev: Zev, period_start: date, period_end: date, *, on_progress=lambda: None,
) -> BulkGenerationResult:
    """Generate an invoice for each member of the ZEV during the billing period.

    ``on_progress`` is called before the shared setup and before each participant.

    Failures are isolated per participant (see ADR 0011) and returned in
    ``failures`` as ``{"participant_id": ..., "participant_name": ..., "error": ...}``.
    A failure in the once-per-batch shared setup is reported as one such
    entry per participant, so the task's FAILED audit event is still written.
    """
    participants = list(zev.participants.for_billing_period(period_start, period_end, include_archived=True))
    # Archived members still count towards the historical allocation weights.
    weight_windows = [
        (p.valid_from, p.valid_to, p.allocation_weight) for p in participants
    ]
    participants = [p for p in participants if p.anonymized_at is None]
    if not participants:
        return BulkGenerationResult([], [])
    on_progress()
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
        logger.exception(Event.INVOICE_FAILED, extra={"zev_id": zev.pk})
        mark_job_failed(exc)
        failures = [{
            "participant_id": str(participant.id),
            "participant_name": participant.full_name,
            "error": str(exc),
        } for participant in participants]
        return BulkGenerationResult([], failures)

    def run(demand_cache=None):
        invoices = []
        failures = []
        for participant in participants:
            on_progress()
            try:
                invoices.append(generate_invoice(
                    participant, period_start, period_end,
                    generation_context=generation_context, demand_cache=demand_cache,
                ))
            except SoftTimeLimitExceeded:
                # A soft time limit must abort the whole run, not be recorded as one
                # participant's failure; swallowing it would let the loop run into the
                # hard limit and drop the audit event entirely.
                raise
            except Exception as exc:
                logger.exception(Event.INVOICE_FAILED, extra={"zev_id": zev.pk})
                mark_job_failed(exc)
                failure = {
                    "participant_id": str(participant.id),
                    "participant_name": participant.full_name,
                    "error": str(exc),
                }
                if isinstance(exc, DynamicTariffError):
                    failure.update(exc.as_dict())
                failures.append(failure)
        return BulkGenerationResult(invoices, failures)

    demand = Tariff.objects.filter(zev=zev, billing_mode=BillingMode.DEMAND)
    if not active_during(demand, period_start, period_end).exists():
        return run()
    # Keep a batch-local snapshot only while the reading and tariff locks are held.
    # Each participant still has its own savepoint and failure report.
    with transaction.atomic():
        lock_participant_links(zev.pk, shared=True)
        # Keep single generation's participant-before-billing lock order.
        lock_zev_key_share(zev.pk)
        list(Participant.objects.filter(zev=zev).select_for_update().order_by("pk").values_list("pk", flat=True))
        lock_demand_inputs(zev.pk)
        return run({})
