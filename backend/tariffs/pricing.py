"""Shared tariff validity, unit-price and VAT rules, as the invoice engine bills them.

Band choice at an instant is ``tariffs.periods.resolve_band``.
"""
from __future__ import annotations

import bisect
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Iterator
from uuid import UUID

from accounts.models import VatRate
from allocation.validity import civil_date, date_in_window, period_start_dt
from allocation.validity import is_active_during as is_active_during
from tariffs.dynamic.models import DynamicPricePoint
from tariffs.models import BillingMode, EnergyType, FeedInPricingMode, Tariff, TariffCategory, TariffPeriod
from tariffs.periods import resolve_band
from zev.models import VatMode

_ONE = Decimal("1")
_UNRESOLVED = object()  # price_at's band was not passed: None means "resolved, no band"


# ─── Validity ─────────────────────────────────────────────────────────────────


def is_active(item, day: date) -> bool:
    """Whether a tariff or VAT rate is in force on ``day``."""
    return date_in_window(day, item.valid_from, item.valid_to)


# ─── VAT ──────────────────────────────────────────────────────────────────────


def invoice_vat_rate(period_end: date) -> Decimal:
    """The VAT rate an invoice is billed at, 0 when no rate is in force."""
    # One rate per invoice: the one on period_end, even across a rate change (ADR 0016, billing spec §4.8).
    rate = VatRate.active_for_day(period_end)
    return Decimal(rate.rate) if rate else Decimal("0")


def daily_vat_rate(rates: Iterable[VatRate], day: date) -> Decimal:
    """The VAT rate in force on ``day`` among already-loaded ``rates``, 0 when none is."""
    # A day-by-day view steps on the day the rate changes (tariff progression spec §5.5).
    for rate in rates:
        if is_active(rate, day):
            return Decimal(rate.rate)
    return Decimal("0")


# Categories a non-registered ZEV pays non-recoverable VAT on: the grid
# operator bills Netznutzung, SDL, the Netzzuschlag, the cantonal/communal
# levies and the metering charge with VAT, and grid energy is bought from a
# supplier with VAT. The ZEV's own local (solar) energy and the feed-in
# credit it pays participants carry no input VAT.
_VAT_BEARING_CATEGORIES = frozenset({
    TariffCategory.GRID_FEES,
    TariffCategory.LEVIES,
    TariffCategory.METERING,
})


def bears_input_vat(tariff: Tariff) -> bool:
    """Whether this tariff's cost reaches an unregistered ZEV carrying VAT (ADR 0016)."""
    # Negative export rates still settle at net. Fees can retain a stale energy type.
    if tariff.energy_type == EnergyType.FEED_IN and tariff.billing_mode in (
        BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY,
    ):
        return False
    if tariff.category in _VAT_BEARING_CATEGORIES:
        return True
    if tariff.category == TariffCategory.ENERGY:
        return tariff.energy_type == EnergyType.GRID
    return False


def with_input_vat(tariff: Tariff, net: Decimal, rate: Decimal) -> Decimal:
    """``net`` with ``rate`` folded in when the tariff bears input VAT, else ``net``."""
    return net * (_ONE + rate) if bears_input_vat(tariff) else net


def gross_price(vat_mode: str, tariff, net: Decimal, rate: Decimal) -> Decimal | None:
    """What ``net`` becomes once VAT is accounted for, by the ZEV's VAT mode."""
    if vat_mode == VatMode.REGISTERED:
        # Feed-in is outside participant VAT (§4.8). Fixed fees still bear VAT.
        if tariff.billing_mode in (BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY) and tariff.energy_type == EnergyType.FEED_IN:
            return net
        return net * (_ONE + rate)
    if vat_mode == VatMode.INCLUSIVE:
        return with_input_vat(tariff, net, rate)
    return None


# ─── Percentage-of-energy base ────────────────────────────────────────────────


def percentage_base(tariff: Tariff, net_base: Decimal, gross_base: Decimal) -> Decimal:
    """The grid base a percentage-of-energy tariff takes its share of.

    ``gross_base`` is the grid prices with input VAT folded in (equal to
    ``net_base`` outside ``VatMode.INCLUSIVE``). A percentage tariff that bears
    input VAT itself is grossed afterwards, so it takes the net base (grossing
    both would apply the VAT twice); any other takes the gross base.
    """
    return net_base if bears_input_vat(tariff) else gross_base


# ─── Per-kWh price ────────────────────────────────────────────────────────────


def fixed_share_inputs(
    local: Tariff, active: list[Tariff], banded: set[UUID],
) -> tuple[tuple[Tariff, ...], str | None]:
    """Check the complete set of active inputs, including zero-price bands."""
    if sum(t.is_local_energy_base() for t in active) != 1:
        return (), "fixed_share_local_overlap"
    bases = [t for t in active if t.is_feed_in_base()]
    if len(bases) > 1:
        return (), "fixed_share_feed_in_overlap"
    if not bases or not (bases[0].dynamic_source_id or bases[0].pk in banded):
        return (), "fixed_share_feed_in_missing"
    grid = [t for t in active if t.is_grid_component()]
    if not grid or any(not t.dynamic_source_id and t.pk not in banded for t in grid):
        return (), "fixed_share_grid_missing"
    inputs = tuple(t for t in active if t.is_feed_in_reference_for(local))
    if any(not t.dynamic_source_id and t.pk not in banded for t in inputs):
        return (), "fixed_share_add_on_missing"
    return inputs, None


def fixed_share_price(tariff: Tariff, grid: Decimal, feed_in: Decimal) -> Decimal:
    """Keep the signed spread, then apply the optional floor and finally the optional cap."""
    price = feed_in + tariff.producer_share_percent / 100 * (grid - feed_in)
    if tariff.local_zero_floor:
        price = max(Decimal(0), price)
    if tariff.grid_price_cap_percent is not None:
        # A percentage of a negative grid price is higher than the grid price itself.
        price = min(price, grid, tariff.grid_price_cap_percent / 100 * grid)
    return price


class QuarterlyRmpMissing(ValueError):
    """The reference series has no point for exactly the reading’s quarter."""


class OverlappingPriceIntervals(ValueError):
    def __init__(self, start: datetime):
        self.start = start
        super().__init__(f"Overlapping price intervals at {start.isoformat()}.")


class DynamicSeries:
    """Sorted, non-overlapping half-open price intervals for one source."""

    def __init__(self, points: list[tuple[datetime, datetime, Decimal]]):
        self.points = points
        self._starts = []
        previous_end = None
        # Normal fetches enforce this in store_points. Restore can load rows directly.
        for start, end, _price in points:
            if previous_end is not None and start < previous_end:
                raise OverlappingPriceIntervals(start)
            self._starts.append(start)
            previous_end = end

    @classmethod
    def load(
        cls,
        source_id: UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> "DynamicSeries":
        """The source's points, or only those overlapping ``start``..``end``."""
        rows = DynamicPricePoint.objects.filter(source_id=source_id)
        if start is not None and end is not None:
            rows = rows.filter(valid_from__lt=end, valid_to__gt=start)
        elif start is not None or end is not None:
            raise ValueError("start and end must be provided together.")
        rows = rows.order_by("valid_from").values_list(
            "valid_from", "valid_to", "price_chf_per_kwh"
        )
        return cls(list(rows))

    def price_at(self, ts: datetime) -> Decimal | None:
        """The stored price whose interval covers ``ts``, or None for a gap."""
        point = self.point_at(ts)
        return point[2] if point is not None else None

    def point_at(self, ts: datetime) -> tuple[datetime, datetime, Decimal] | None:
        """Return the matching interval and price together."""
        index = bisect.bisect_right(self._starts, ts) - 1
        if index >= 0 and ts < self.points[index][1]:
            return self.points[index]
        return None

    def overlapping(self, start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime, Decimal]]:
        """Yield price intervals that overlap [start, end)."""
        first = max(0, bisect.bisect_right(self._starts, start) - 1)
        for index in range(first, bisect.bisect_left(self._starts, end)):
            point = self.points[index]
            if point[1] > start:
                yield point


def floored(tariff: Tariff, price: Decimal) -> Decimal:
    """A fetched price raised to the tariff's ``minimum_price_chf_per_kwh``, if any."""
    if tariff.minimum_price_chf_per_kwh is not None:
        return max(price, tariff.minimum_price_chf_per_kwh)
    return price


def is_statutory_premium(tariff: Tariff) -> bool:
    """Whether ``tariff`` credits the market price plus the quarter's premium."""
    return bool(tariff.dynamic_source_id) and tariff.feed_in_pricing_mode == FeedInPricingMode.STATUTORY_PREMIUM


#: A premium-mode reading spans one quarter hour; the engine refuses coarser ones.
_READING_SPAN = timedelta(minutes=15)


def quarter_bounds(day: date) -> tuple[date, date]:
    """The first day of the calendar quarter containing ``day``, and of the next one."""
    first_month = 1 + 3 * ((day.month - 1) // 3)
    start = date(day.year, first_month, 1)
    return start, date(day.year + 1, 1, 1) if first_month == 10 else date(day.year, first_month + 3, 1)


def civil_quarter(ts: datetime) -> tuple[datetime, datetime]:
    """The UTC bounds of the Zurich calendar quarter containing ``ts``."""
    start, end = quarter_bounds(civil_date(ts))
    return period_start_dt(start), period_start_dt(end)


def quarterly_reference_price(rmp_series: DynamicSeries, ts: datetime) -> Decimal | None:
    """The reference price for the Zurich quarter containing ``ts``, or None.

    The point must span exactly that quarter, so a monthly or merged point
    reads as missing rather than as the quarter's price.
    """
    point = rmp_series.point_at(ts)
    if point is None or point[:2] != civil_quarter(ts):
        return None
    return point[2]


def _statutory_premium(tariff: Tariff, ts: datetime, rmp_series: DynamicSeries | None) -> Decimal:
    """``max(0, minimum − RMP)`` for the quarter containing ``ts``."""
    if rmp_series is None or tariff.minimum_price_chf_per_kwh is None:
        raise ValueError("Statutory premium pricing needs a minimum and reference series.")
    reference = quarterly_reference_price(rmp_series, ts)
    if reference is None:
        raise QuarterlyRmpMissing
    return max(Decimal("0"), tariff.minimum_price_chf_per_kwh - reference)


def quarter_premium(tariff: Tariff, ts: datetime, rmp_series: DynamicSeries) -> Decimal | None:
    """The premium of the quarter containing ``ts``, or None while its reference price is missing.

    For displays: they show no rate for such a quarter rather than assume a
    zero premium, as billing refuses it (``QuarterlyRmpMissing``).
    """
    try:
        return _statutory_premium(tariff, ts, rmp_series)
    except QuarterlyRmpMissing:
        return None


def price_at(
    tariff: Tariff,
    ts: datetime,
    *,
    series: DynamicSeries | None = None,
    rmp_series: DynamicSeries | None = None,
    band=_UNRESOLVED,
) -> tuple[Decimal | None, TariffPeriod | None]:
    """The per-kWh price of ``tariff`` at ``ts``, and the band that set it.

    A dynamic tariff has no band and returns ``None`` for a missing market
    price. Premium pricing adds the quarter's premium and raises
    ``QuarterlyRmpMissing`` without a reference point for exactly that quarter.
    A static tariff is priced by its band at ``ts`` (``band``, if the caller
    resolved it already) and bills ``Decimal("0")`` without one.
    """
    if tariff.billing_mode == BillingMode.FIXED_SHARE:
        raise ValueError("Fixed share requires both resolved grid and feed-in prices.")
    if tariff.dynamic_source_id:
        if series is None:
            raise ValueError("A dynamic tariff is priced from its series.")
        market = series.point_at(ts)
        if market is None:
            return None, None
        _valid_from, valid_to, price = market
        if not is_statutory_premium(tariff):
            return floored(tariff, price), None
        # The whole reading must earn one market price.
        if ts.astimezone(timezone.utc) + _READING_SPAN > valid_to:
            return None, None
        return price + _statutory_premium(tariff, ts, rmp_series), None
    if band is _UNRESOLVED:
        band = resolve_band(tariff.periods.all(), ts)
    return (band.price_chf_per_kwh if band is not None else Decimal("0")), band
