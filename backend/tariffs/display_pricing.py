"""Representative tariff prices for API responses and PDFs."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from django.db.models import Q

from accounts.models import VatRate
from allocation.validity import period_window
from zev.models import VatMode, Zev
from .price_feed.prices import published_series, resolved_slots
from .dynamic.pricing import DISPLAY_PRICE_QUANTUM, DynamicPriceSummary, summarize_dynamic_tariff, summarize_with_points
from .models import BillingMode, EnergyType, PeriodType, Tariff
from .pricing import is_active


@dataclass(frozen=True)
class GridBaseSummary:
    price_chf_per_kwh: Decimal | None
    dynamic_status: str | None
    reference_date: date

    @property
    def has_effective_price(self) -> bool:
        """Documents print positive static totals and any available dynamic total."""
        return self.price_chf_per_kwh is not None and (
            self.price_chf_per_kwh > 0 or self.dynamic_status is not None
        )

    def as_dict(self) -> dict:
        return {
            "price_chf_per_kwh": str(self.price_chf_per_kwh) if self.price_chf_per_kwh is not None else None,
            "dynamic_status": self.dynamic_status,
            "reference_date": self.reference_date.isoformat(),
        }


def display_grid_base_summary(
    grid_tariffs, *, as_of: date,
    dynamic_summaries: dict[UUID, DynamicPriceSummary] | None = None,
) -> GridBaseSummary:
    """Sum representative prices for grid tariffs prefiltered to as_of.

    An unpriced representative band or dynamic input makes the whole base unavailable.
    """
    total = Decimal("0")
    missing_static = False
    dynamic_status = None
    for tariff in grid_tariffs:
        if tariff.dynamic_source_id:
            summary = (
                dynamic_summaries[tariff.pk] if dynamic_summaries is not None
                else summarize_dynamic_tariff(tariff, as_of=as_of)
            )
            if summary.average_chf_per_kwh is None:
                return GridBaseSummary(None, "unavailable", as_of)
            total += summary.average_chf_per_kwh
            if summary.status == "partial":
                dynamic_status = "partial"
            elif dynamic_status is None:
                dynamic_status = "complete"
            continue
        periods = list(tariff.periods.all())
        for kind in (PeriodType.FLAT, PeriodType.HIGH, PeriodType.LOW):
            representative = next((period for period in periods if period.period_type == kind), None)
            if representative is not None:
                break
        else:
            representative = periods[0] if periods else None
        if representative is None:
            continue
        if representative.price_chf_per_kwh is None:
            missing_static = True
        else:
            total += representative.price_chf_per_kwh
    return GridBaseSummary(None if missing_static else total, dynamic_status, as_of)


@dataclass(frozen=True)
class TariffDisplaySummaries:
    fixed_shares: dict[UUID, dict]
    dynamic_prices: dict[UUID, DynamicPriceSummary]
    percentage_bases: dict[UUID, GridBaseSummary]


def _with_display_dependencies(tariffs):
    """Complete a page or single-object response without replacing any supplied revision."""
    fixed = {t.zev_id for t in tariffs if t.billing_mode == BillingMode.FIXED_SHARE}
    pct = {t.zev_id for t in tariffs if t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY}
    if not (fixed or pct):
        return tariffs
    missing = Tariff.objects.filter(
        Q(zev_id__in=fixed, energy_type__in=[EnergyType.LOCAL, EnergyType.FEED_IN])
        | Q(zev_id__in=fixed | pct, energy_type=EnergyType.GRID, billing_mode=BillingMode.ENERGY)
    ).exclude(pk__in=[t.pk for t in tariffs]).select_related("dynamic_source", "rmp_source").prefetch_related("periods")
    return [*tariffs, *missing]


def fixed_share_summary(tariff, as_of):
    return build_tariff_display_summaries([tariff], as_of=as_of, partial=True).fixed_shares[tariff.pk]


def _fixed_share_days(tariffs, candidates, as_of):
    """Resolve only the requested day inside each version. Never shift to a stale publication."""
    versions = [t for t in tariffs if t.billing_mode == BillingMode.FIXED_SHARE]
    if not versions:
        return {}, {}
    by_zev = {t.zev_id: [] for t in versions}
    for t in candidates:
        if t.zev_id in by_zev:
            by_zev[t.zev_id].append(t)
    modes = dict(Zev.objects.filter(pk__in=by_zev).values_list("pk", "vat_mode"))
    rates = list(VatRate.objects.all()) if VatMode.INCLUSIVE in modes.values() else []
    windows = defaultdict(list)
    days = {}
    for version in versions:
        day = max(version.valid_from, min(as_of, version.valid_to or as_of))
        # The first and last calendar dates have no UTC bounds for both Swiss midnights.
        day = min(max(day, date.min + timedelta(days=1)), date.max - timedelta(days=1))
        start, end = period_window(day, day)
        active = [
            t for t in by_zev[version.zev_id] if is_active(t, day)
            and (t.is_local_energy_base() or t.is_grid_component() or t.is_feed_in_reference_for(version))
        ]
        for t in active:
            for source in (t.dynamic_source_id, t.rmp_source_id):
                if source:
                    windows[source].append((start, end))
        mode = VatMode.INCLUSIVE if modes[version.zev_id] == VatMode.INCLUSIVE else VatMode.NOT_REGISTERED
        days[version.pk] = (day, start, end, active, mode, rates)
    return days, windows


def _daily_mean(day, start, end, active, mode, rates, rows_by_source):
    """Mean over one complete Zurich day within this version, without local fee lines."""
    series = published_series(active, start, end, rows_by_source=rows_by_source)
    total = Decimal(0)
    for left, right, prices in resolved_slots(active, EnergyType.LOCAL, mode, rates, start, end, series=series):
        if prices is None:
            return {"reference_date": day.isoformat(), "price_chf_per_kwh": None}
        total += prices[1] * int((right - left).total_seconds())
    average = total / int((end - start).total_seconds())
    return {
        "reference_date": day.isoformat(),
        "price_chf_per_kwh": str(average.quantize(DISPLAY_PRICE_QUANTUM, rounding=ROUND_HALF_UP)),
    }


def build_tariff_display_summaries(
    tariffs: Sequence[Tariff], *, as_of: date, partial: bool = False,
) -> TariffDisplaySummaries:
    """Build display summaries keyed by tariff ID.

    Pass partial=True for a single object or page missing some dependencies.
    Only the requested versions get summaries, including on a partial response.
    """
    requests = {(t.pk, as_of): (t, as_of) for t in tariffs if t.dynamic_source_id}
    candidates = _with_display_dependencies(tariffs) if partial else tariffs
    grids_by_zev, bases = {}, {}
    for tariff in candidates:
        if tariff.is_grid_component():
            grids_by_zev.setdefault(tariff.zev_id, []).append(tariff)
    for tariff in tariffs:
        if tariff.billing_mode != BillingMode.PERCENTAGE_OF_ENERGY:
            continue
        reference = max(tariff.valid_from, min(as_of, tariff.valid_to or as_of))
        grids = [
            grid for grid in grids_by_zev.get(tariff.zev_id, [])
            if is_active(grid, reference) and (grid.dynamic_source_id or grid.periods.all())
        ]
        bases[tariff.pk] = (reference, grids)
        for grid in grids:
            if grid.dynamic_source_id:
                requests[grid.pk, reference] = (grid, reference)

    days, windows = _fixed_share_days(tariffs, candidates, as_of)
    summaries, rows = summarize_with_points(requests, windows)
    return TariffDisplaySummaries(
        fixed_shares={pk: _daily_mean(*args, rows) for pk, args in days.items()},
        dynamic_prices={
            tariff.pk: summaries[tariff.pk, as_of] for tariff in tariffs if tariff.dynamic_source_id
        },
        percentage_bases={
            # An empty sum is not an explicitly priced zero.
            pk: display_grid_base_summary(grids, as_of=reference, dynamic_summaries={
                grid.pk: summaries[grid.pk, reference] for grid in grids if grid.dynamic_source_id
            }) if grids else GridBaseSummary(None, None, reference)
            for pk, (reference, grids) in bases.items()
        },
    )
