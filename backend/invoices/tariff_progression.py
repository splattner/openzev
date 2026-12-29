"""Combine per-kWh tariffs over time (SPEC-2026-tariff-progression).

For each energy type, group month, weekday and time ranges with the same
combination of bands into a chart line (slot). Resolve bands as in billing
with ``tariffs.periods.resolve_band``. Percentage tariffs use the simultaneous
grid prices, and VAT follows ``Zev.vat_mode``. Report fixed fees separately.

Dynamic tariffs use the duration-weighted mean within each slot and interval
(at most one calendar month), including in the percentage base. Report
missing and partial price coverage alongside the estimates.
"""
from __future__ import annotations

import json
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import chain
from typing import NamedTuple

from django.utils import timezone

from accounts.models import VatRate
from allocation.validity import period_start_dt, period_window, wall_clock
from tariffs.dynamic.models import DynamicPricePoint
from tariffs.dynamic.pricing import load_display_series
from tariffs.models import ENERGY_BILLING_MODES, BillingMode, EnergyType, TariffCategory
from tariffs.price_feed.prices import published_series, resolved_slots, slot_pricer
from tariffs.periods import month_ranges, months_of, resolve_band
from tariffs.pricing import (
    daily_vat_rate,
    floored,
    gross_price,
    is_active,
    is_active_during,
    is_statutory_premium,
    percentage_base,
    quarter_bounds,
    quarter_premium,
    with_input_vat,
)
from tariffs.series import series_key, sort_versions
from zev.models import VatMode

#: The most slots one interval may produce: 12 months times two bands, the most a
#: single seasonal HT/NT tariff gives. Beyond it the chart would be unreadable.
MAX_SLOTS_PER_INTERVAL = 24

_PRICE_STEP = Decimal("0.00001")
_FEE_STEP = Decimal("0.01")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")

#: A non-leap year in which every month holds every weekday at least four times,
#: so each (month, weekday) pair has a real date to resolve bands on.
_REFERENCE_YEAR = 2025

#: Fixed-fee billing modes: (unit, scope). ``community`` fees are what the whole
#: community pays, divided between participants by ``split_key``.
_FEE_MODES = {
    BillingMode.MONTHLY_FEE: ("month", "participant"),
    BillingMode.YEARLY_FEE: ("year", "participant"),
    BillingMode.PER_METERING_POINT_MONTHLY_FEE: ("month", "metering_point"),
    BillingMode.PER_METERING_POINT_YEARLY_FEE: ("year", "metering_point"),
    BillingMode.SHARED_MONTHLY_FEE: ("month", "community"),
    BillingMode.SHARED_YEARLY_FEE: ("year", "community"),
}

_CATEGORY_ORDER = [category for category in TariffCategory.values if category != TariffCategory.OTHER]
_ALL_MONTHS = tuple(range(1, 13))
_ALL_WEEKDAYS = tuple(range(7))
_ALL_DAY = ({"from": "00:00", "to": "24:00"},)


class UnsupportedDate(ValueError):
    """A dynamic price needs a Swiss day without representable UTC bounds."""


class TooManyBands(Exception):
    """An interval resolves to more slots than a chart can show."""


def _d(value) -> Decimal:
    return Decimal("0") if value is None else Decimal(str(value))


def _quantised(value: Decimal, step: Decimal = _PRICE_STEP) -> Decimal:
    return value.quantize(step, rounding=ROUND_HALF_UP)


def _text(value: Decimal | None, step: Decimal = _PRICE_STEP) -> str | None:
    return None if value is None else str(_quantised(value, step))


def _coverage_text(coverage: Decimal | None) -> str | None:
    if coverage is None:
        return None
    rounded = _quantised(coverage, Decimal("0.0001"))
    # Reserve both endpoints for exact matches, even for sub-second gaps.
    return format(coverage if 0 < coverage < 1 and rounded in (0, 1) else rounded, "f")


def _clock(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _representable_quarter(day: date) -> bool:
    # A premium requires a point spanning the exact Swiss calendar quarter.
    return not ((day.year == date.min.year and day.month <= 3) or (day.year == date.max.year and day.month >= 10))


def _reference_dates() -> dict[tuple[int, int], date]:
    dates: dict[tuple[int, int], date] = {}
    day = date(_REFERENCE_YEAR, 1, 1)
    while day.year == _REFERENCE_YEAR:
        dates.setdefault((day.month, day.weekday()), day)
        day += timedelta(days=1)
    return dates


_REFERENCE_DATES = _reference_dates()


class _Cells:
    """The year as (month, weekday, part-of-day) cells, and the bands in them.

    Parts of the day are cut at every window edge of every band in the request,
    so within one part no band can change. A tariff's band in a cell is resolved
    once for the whole request.
    """

    def __init__(self, tariffs, periods_of):
        edges = {time(0, 0)}
        for tariff in tariffs:
            for period in periods_of(tariff):
                for edge in (period.time_from, period.time_to):
                    if edge is not None:
                        edges.add(edge.replace(second=0, microsecond=0))
        self.starts = sorted(edges)
        self.cells = [
            (month, weekday, part)
            for month in _ALL_MONTHS
            for weekday in _ALL_WEEKDAYS
            for part in range(len(self.starts))
        ]
        self._periods_of = periods_of
        self._memo: dict[tuple, object] = {}

    def index(self, month: int, weekday: int, part: int) -> int:
        """Position of a cell in ``cells`` (months outermost, parts innermost)."""
        return ((month - 1) * 7 + weekday) * len(self.starts) + part

    def part_of(self, clock: time) -> int:
        return bisect_right(self.starts, clock) - 1

    def spans(self, begin: datetime, finish: datetime):
        """Split at Swiss band edges and hour boundaries, counting elapsed microseconds."""
        while begin < finish:
            local = wall_clock(begin)
            part = self.part_of(local.time())
            edge = self.starts[part + 1] if part + 1 < len(self.starts) else None
            minute = edge.minute if edge and edge.hour == local.hour else 60
            stop = min(finish, begin + timedelta(
                minutes=minute - local.minute, seconds=-local.second, microseconds=-local.microsecond,
            ))
            yield local.date(), part, (stop - begin) // timedelta.resolution
            begin = stop

    def band(self, tariff, index: int):
        key = (tariff.pk, index)
        try:
            return self._memo[key]
        except KeyError:
            month, weekday, part = self.cells[index]
            # A naive datetime is read as the Swiss wall clock by ``resolve_band``.
            moment = datetime.combine(_REFERENCE_DATES[month, weekday], self.starts[part])
            band = self._memo[key] = resolve_band(self._periods_of(tariff), moment)
            return band

    def day_cells(self, day: date) -> range:
        first = self.index(day.month, day.weekday(), 0)
        return range(first, first + len(self.starts))

    def needs_grid_on(self, tariff, day: date) -> bool:
        return any(self.band(tariff, i).percentage for i in self.day_cells(day))

    def occurring(self, start: date, end: date) -> set[int]:
        """Static bands need only presence. Both calendar limits are ordinary Swiss days."""
        found = set()
        if start == date.min:
            found.update(self.day_cells(start))
            start += timedelta(days=1)
        if end == date.max:
            found.update(self.day_cells(end))
            end -= timedelta(days=1)
        if start <= end:
            found.update(
                self.index(day.month, day.weekday(), part)
                for day, part, _ in self.spans(*period_window(start, end))
            )
        return found

    def _windows(self, parts: list[int]) -> tuple:
        runs: list[list[int]] = []
        for part in parts:
            if runs and runs[-1][1] == part:
                runs[-1][1] = part + 1
            else:
                runs.append([part, part + 1])
        last = len(self.starts)
        windows = [
            (_clock(self.starts[first]), _clock(self.starts[end]) if end < last else "24:00")
            for first, end in runs
        ]
        # A band that runs past midnight is two cells of the same weekday set:
        # report it the way the model stores it, as one window with from > to.
        if len(windows) > 1 and windows[0][0] == "00:00" and windows[-1][1] == "24:00":
            windows = [(windows[-1][0], windows[0][1]), *windows[1:-1]]
        return tuple(windows)

    def rules(self, indices: list[int]) -> list[dict]:
        """Fold a slot's cells into months / weekdays / windows rules."""
        parts: dict[tuple[int, int], list[int]] = defaultdict(list)
        for index in indices:
            month, weekday, part = self.cells[index]
            parts[month, weekday].append(part)

        by_month: dict[int, dict[tuple, list[int]]] = defaultdict(lambda: defaultdict(list))
        for (month, weekday), found in parts.items():
            by_month[month][self._windows(sorted(found))].append(weekday)

        months_by_shape: dict[tuple, list[int]] = defaultdict(list)
        for month, groups in by_month.items():
            shape = tuple(sorted((tuple(sorted(days)), windows) for windows, days in groups.items()))
            months_by_shape[shape].append(month)

        rules = [
            {
                "months": sorted(months),
                "weekdays": list(days),
                "windows": [{"from": start, "to": end} for start, end in windows],
            }
            for shape, months in months_by_shape.items()
            for days, windows in shape
        ]
        rules.sort(key=lambda rule: (rule["windows"][0]["from"], rule["months"][0], rule["weekdays"][0]))
        return rules


class _DynamicMeans:
    """Fetched prices of dynamic tariffs, as duration-weighted means over cells.

    A stored interval counts for every cell it overlaps, weighted by elapsed
    time. The engine prices a reading with the stored interval
    that covers it and resolves its band by the reading's own time, so a price
    valid for a quarter (BFE) covers every day of it, and an hourly price that
    straddles a band edge counts in both bands. A tariff's floor (feed-in only) is
    applied per interval, as the engine applies it per price lookup; a statutory
    premium tariff adds the premium of each day's quarter instead, and counts a
    price as missing while that quarter's reference price is.
    """

    def __init__(self, tariffs, bounds, cells, shared_sources, window):
        self._cells = cells
        self._bounds = bounds
        self._stats: dict[tuple, dict[int, list]] = defaultdict(dict)
        self._expected: dict[int, dict[int, int]] = {}
        if tariffs and window:
            self._load(tariffs, shared_sources, *window)

    def _load(self, tariffs, shared_sources, window_start, window_end) -> None:
        starts = [start for start, _end in self._bounds]
        # Per source, each tariff with its stats per interval (None while it is not in force).
        by_source: dict = defaultdict(list)
        for tariff in tariffs:
            by_source[tariff.dynamic_source_id].append((tariff, [
                self._stats[tariff.pk, index] if is_active(tariff, start) else None
                for index, start in enumerate(starts)
            ]))
        reference_series = load_display_series({
            t.rmp_source_id: [(window_start, window_end)] for t in tariffs if is_statutory_premium(t)
        })
        premiums: dict[tuple, Decimal | None] = {}

        def rate(tariff, price: Decimal, day: date) -> Decimal | None:
            if not is_statutory_premium(tariff):
                return floored(tariff, price)
            if not _representable_quarter(day):
                return None
            quarter, _ = quarter_bounds(day)
            if (tariff.pk, quarter) not in premiums:
                premiums[tariff.pk, quarter] = quarter_premium(
                    tariff, period_start_dt(quarter), reference_series[tariff.rmp_source_id],
                )
            premium = premiums[tariff.pk, quarter]
            return None if premium is None else price + premium

        # (interval, first cell of the day) per day: the same for every price of that day.
        days: dict[date, tuple[int, int]] = {}
        cells = self._cells
        for source_id, priced in by_source.items():
            # By overlap, not by start: a quarterly price began before the range it still covers.
            # One query per source, so no row carries (and parses) the source's UUID.
            if source_id in shared_sources:
                rows = shared_sources[source_id].points
            else:
                rows = DynamicPricePoint.objects.filter(
                    source_id=source_id, valid_from__lt=window_end, valid_to__gt=window_start,
                ).values_list("valid_from", "valid_to", "price_chf_per_kwh").iterator(chunk_size=5000)
            for valid_from, valid_to, price in rows:
                price = Decimal(price)
                for day, part, elapsed in cells.spans(max(valid_from, window_start), min(valid_to, window_end)):
                    if day not in days:
                        days[day] = (bisect_right(starts, day) - 1, cells.index(day.month, day.weekday(), 0))
                    index, first_cell = days[day]
                    for tariff, stats in priced:
                        cell_stats = stats[index]
                        if cell_stats is None:
                            continue
                        billed = rate(tariff, price, day)
                        if billed is None:
                            continue
                        entry = cell_stats.get(first_cell + part)
                        if entry is None:
                            entry = cell_stats[first_cell + part] = [Decimal("0"), 0]
                        entry[0] += billed * elapsed
                        entry[1] += elapsed

    def expected_duration(self, index: int, cells: list[int]) -> int:
        if len(cells) == len(self._cells.cells):
            # A single all-hours slot needs no per-hour walk (even across DST).
            start, end = period_window(*self._bounds[index])
            return (end - start) // timedelta.resolution
        if index not in self._expected:
            expected: dict[int, int] = defaultdict(int)
            for day, part, elapsed in self._cells.spans(*period_window(*self._bounds[index])):
                expected[self._cells.index(day.month, day.weekday(), part)] += elapsed
            self._expected[index] = expected
        return sum(self._expected[index].get(cell, 0) for cell in cells)

    def mean(self, tariff, index: int, cells: list[int], duration: int) -> tuple[Decimal | None, Decimal]:
        """(mean CHF/kWh, share of the slot's hours covered) of ``tariff`` over ``cells``.

        The mean is ``None`` when nothing was fetched for them.
        """
        stats = self._stats.get((tariff.pk, index), {})
        weighted, covered = Decimal("0"), 0
        for cell in cells:
            entry = stats.get(cell)
            if entry:
                weighted += entry[0]
                covered += entry[1]
        if not covered:
            return None, Decimal("0")
        coverage = min(Decimal(covered) / duration, _ONE)
        return weighted / covered, coverage


def _is_all_hours(rules: list[dict]) -> bool:
    return (
        len(rules) == 1
        and tuple(rules[0]["months"]) == _ALL_MONTHS
        and tuple(rules[0]["weekdays"]) == _ALL_WEEKDAYS
        and tuple(rules[0]["windows"]) == _ALL_DAY
    )


def _vat_boundaries(rates: list) -> set[date]:
    days = set()
    for rate in rates:
        days.add(rate.valid_from)
        if rate.valid_to is not None and rate.valid_to < date.max:
            days.add(rate.valid_to + timedelta(days=1))
    return days


def _default_range(typed, today: date) -> tuple[date, date]:
    if not typed:
        return today, today
    start = min(tariff.valid_from for tariff in typed)
    # An open-ended version is drawn up to today, as the single-tariff chart does.
    # 9999-12-31 is the usual placeholder for "no end".
    end = max(
        max(today, tariff.valid_from) if tariff.valid_to in (None, date.max) else tariff.valid_to
        for tariff in typed
    )
    return start, max(start, end)


def _month_starts(first: date, last: date):
    """The first day of every calendar month after ``first``, up to ``last``."""
    month = first
    while (month.year, month.month) < (last.year, last.month):
        month = date(month.year + (month.month // 12), month.month % 12 + 1, 1)
        yield month


def _interval_bounds(boundaries, first: date, last: date):
    starts = sorted(day for day in boundaries if first <= day <= last)
    return [
        (start, starts[position + 1] - timedelta(days=1) if position + 1 < len(starts) else last)
        for position, start in enumerate(starts)
    ]


def _dynamic_ranges(uses, cells, first: date, last: date):
    """Intersect each source tariff with the tariff using it and the chart."""
    for source, consumer in uses:
        start = max(first, source.valid_from, consumer.valid_from)
        end = min(last, source.valid_to or last, consumer.valid_to or last)
        # A mixed percentage may need no grid price on the boundary day.
        if consumer.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
            if start == date.min and not cells.needs_grid_on(consumer, start):
                start += timedelta(days=1)
            if end == date.max and not cells.needs_grid_on(consumer, end):
                end -= timedelta(days=1)
        if start <= end:
            yield start, end


class _Component(NamedTuple):
    tariff: object
    #: The band that priced it; ``None`` for a dynamic tariff, which has none.
    band: object | None
    net: Decimal
    gross: Decimal | None
    share: Decimal | None = None
    #: Share of the slot's hours with a fetched price, for a dynamic tariff.
    coverage: Decimal | None = None


def build_progression(
    zev,
    tariffs,
    energy_type: str,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    today: date | None = None,
) -> dict:
    """The combined progression of ``energy_type`` for ``zev``.

    ``tariffs`` are the ZEV's tariffs the caller may see, with ``periods``
    prefetched. Raises :class:`UnsupportedDate` for an unrepresentable dynamic window
    and :class:`TooManyBands` above :data:`MAX_SLOTS_PER_INTERVAL`.
    """
    today = today or timezone.localdate()
    tariffs = list(tariffs)
    vat_mode = zev.vat_mode
    with_vat = vat_mode != VatMode.NOT_REGISTERED
    rates = list(VatRate.objects.all()) if with_vat else []

    periods_cache: dict = {}

    def periods_of(tariff):
        if tariff.pk not in periods_cache:
            periods_cache[tariff.pk] = list(tariff.periods.all())
        return periods_cache[tariff.pk]

    typed = [t for t in tariffs if t.billing_mode in ENERGY_BILLING_MODES and t.energy_type == energy_type]
    default_from, default_to = _default_range(typed, today)
    range_from = date_from or default_from
    range_to = date_to or max(default_to, range_from)

    def overlaps_range(tariff) -> bool:
        return is_active_during(tariff, range_from, range_to)

    # Keep all versions for category spans, but only prices within the
    # selected range contribute band edges or require fetched data.
    in_range = [t for t in typed if overlaps_range(t)]
    displayed = [t for t in in_range if not t.dynamic_source_id]
    dynamic_typed = [t for t in in_range if t.dynamic_source_id]
    fixed = [t for t in displayed if t.billing_mode == BillingMode.FIXED_SHARE]
    fixed_inputs = [
        (t, f) for t in tariffs for f in fixed
        if (t.is_grid_component() or t.is_feed_in_reference_for(f))
        and is_active_during(t, max(f.valid_from, range_from), min(f.valid_to or range_to, range_to))
    ]
    dependencies = list(dict.fromkeys(t for t, _ in fixed_inputs))
    fetched = [t for t in dependencies if t.dynamic_source_id]
    expected = {t.category for t in displayed if periods_of(t) or t in fixed}
    expected |= {t.category for t in dynamic_typed}
    expected_categories = [c for c in _CATEGORY_ORDER if c in expected]
    # A category is only *missing* inside its own span, like a gap between the
    # versions of one tariff (``tariffs.series.find_gaps``): before its first tariff
    # starts, or after its last one has ended, it simply was not charged.
    spans: dict = {}
    for tariff in typed:
        first, last = spans.get(tariff.category, (tariff.valid_from, tariff.valid_to or date.max))
        spans[tariff.category] = (
            min(first, tariff.valid_from), max(last, tariff.valid_to or date.max),
        )

    percentages = [
        t for t in displayed
        if t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY and any(b.percentage for b in periods_of(t))
    ]
    grid = [t for t in tariffs if t.is_grid_component() and overlaps_range(t)] if percentages else []
    grid_static = [t for t in grid if not t.dynamic_source_id]
    grid_dynamic = [t for t in grid if t.dynamic_source_id]
    shaping_pool = displayed + dependencies + grid_static
    cells = _Cells(dict.fromkeys(shaping_pool), periods_of)
    # Dynamic tariffs that price this view: its own, and the grid base of a percentage tariff.
    dynamic_pool = list(dict.fromkeys(dynamic_typed + grid_dynamic))

    # Breakpoints: wherever a tariff that matters starts or stops, or the VAT rate changes.
    boundaries = {range_from}
    for tariff in in_range + dependencies + grid:
        boundaries.add(tariff.valid_from)
        if tariff.valid_to is not None and tariff.valid_to < range_to:
            boundaries.add(tariff.valid_to + timedelta(days=1))
    if with_vat:
        boundaries |= _vat_boundaries(rates)

    # Bound the UTC query and monthly splits by when a fetched price is
    # actually used. A short-lived share can reference an open-ended source.
    uses = chain(
        ((t, t) for t in dynamic_typed),
        ((g, p) for g in grid_dynamic for p in percentages),
        ((t, f) for t, f in fixed_inputs if t.dynamic_source_id),
    )
    dynamic_ranges = set(_dynamic_ranges(uses, cells, range_from, range_to))
    window = None
    if dynamic_ranges:
        first = min(start for start, _ in dynamic_ranges)
        last = max(end for _, end in dynamic_ranges)
        if first == date.min:
            raise UnsupportedDate("to" if date_to == date.min and date_from is None else "from")
        if last == date.max:
            raise UnsupportedDate("from" if date_from == date.max and date_to is None else "to")
        window = period_window(first, last)
        for start, end in dynamic_ranges:
            boundaries.add(start)
            if end < range_to:
                boundaries.add(end + timedelta(days=1))
            boundaries.update(_month_starts(start, end))
    # With no grid price, a seasonal 0% can be the only known price. End
    # its line at the season boundary instead of extending it across a gap.
    for tariff in percentages:
        bands = periods_of(tariff)
        if all(b.percentage for b in bands):
            continue
        changes = {
            month for band in bands
            for start, end in month_ranges(months_of(band))
            for month in (start, end % 12 + 1)
        }
        if changes:
            first = max(range_from, tariff.valid_from)
            last = min(range_to, tariff.valid_to or range_to)
            for start, end in _interval_bounds(boundaries, first, last):
                if not any(is_active(g, start) and periods_of(g) for g in grid_static):
                    boundaries.update(day for day in _month_starts(start, end) if day.month in changes)
    # Nothing to chart without a tariff of this type, however long the range.
    bounds = _interval_bounds(boundaries, range_from, range_to) if typed else []
    # A percentage tariff and a fixed share can reference the same grid history.
    # Keep the existing streaming path for sources needed by only the ordinary chart.
    shared_sources = {}
    series = {}
    if fetched and window:
        start, end = window
        shared = {t.dynamic_source_id for t in fetched} & {t.dynamic_source_id for t in dynamic_pool}
        shared_sources = load_display_series({pk: [(start, end)] for pk in shared})
        series = published_series(fetched, start, end, rows_by_source=shared_sources)
    dynamic = _DynamicMeans(dynamic_pool, bounds, cells, shared_sources, window)

    intervals = [
        _interval(
            position, start, end, vat_mode=vat_mode, rates=rates, cells=cells, periods_of=periods_of,
            displayed=displayed, dynamic_typed=dynamic_typed, grid_static=grid_static,
            grid_dynamic=grid_dynamic, dynamic=dynamic, spans=spans, dependencies=dependencies, series=series,
        )
        for position, (start, end) in enumerate(bounds)
    ]

    lines = _assign_lines(intervals)

    return {
        "zev": str(zev.pk),
        "energy_type": energy_type,
        "vat_mode": vat_mode,
        "from": range_from.isoformat(),
        "to": range_to.isoformat(),
        "expected_categories": expected_categories,
        "lines": lines,
        "intervals": intervals,
        "fixed_fees": _fixed_fees(
            tariffs, vat_mode=vat_mode, rates=rates,
            date_from=date_from, date_to=date_to,
        ),
    }


def _interval(position, start, end, *, vat_mode, rates, cells, periods_of, displayed, dynamic_typed,
              grid_static, grid_dynamic, dynamic, spans, dependencies, series) -> dict:
    with_vat = vat_mode != VatMode.NOT_REGISTERED
    rate = daily_vat_rate(rates, start) if with_vat else Decimal("0")

    active = [t for t in displayed if is_active(t, start)]
    active_dynamic = [t for t in dynamic_typed if is_active(t, start)]
    priceable = [t for t in active if periods_of(t)]
    energy = [t for t in priceable if t.billing_mode == BillingMode.ENERGY]
    percentage = [t for t in priceable if t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY]
    needs_grid = any(b.percentage for t in percentage for b in periods_of(t))
    if needs_grid and start == end and start in (date.min, date.max):
        needs_grid = any(cells.needs_grid_on(t, start) for t in percentage)
    base = [g for g in grid_static if is_active(g, start) and periods_of(g)] if needs_grid else []
    base_dynamic = [g for g in grid_dynamic if is_active(g, start)] if needs_grid else []
    present = {t.category for t in active + active_dynamic}
    missing = [
        c for c in _CATEGORY_ORDER
        if c in spans and c not in present and spans[c][0] < start and end < spans[c][1]
    ]

    fixed = next((t for t in active if t.billing_mode == BillingMode.FIXED_SHARE), None)
    inputs = [
        t for t in dependencies if is_active(t, start) and (t.is_grid_component() or t.is_feed_in_reference_for(fixed))
    ] if fixed else []
    static_inputs = [t for t in inputs if not t.dynamic_source_id and periods_of(t)]
    shaping = list({t.pk: t for t in [*energy, *percentage, *base, *static_inputs]}.values())
    bandless = [t for t in active if not periods_of(t) and t.billing_mode != BillingMode.FIXED_SHARE]
    flags: dict = {}
    slots = []
    if energy or percentage or active_dynamic or fixed:
        groups: dict[tuple, list[int]] = defaultdict(list)
        for index in range(len(cells.cells)):
            groups[tuple(cells.band(t, index).pk for t in shaping)].append(index)
        durations = {}
        # Skip bands that never occur. A full year covers every month and weekday.
        if active_dynamic or base_dynamic:
            durations = {key: dynamic.expected_duration(position, indices) for key, indices in groups.items()}
            groups = {key: indices for key, indices in groups.items() if durations[key]}
        elif len(groups) > 1 and (end - start).days < 365:
            occurring = cells.occurring(start, end)
            groups = {key: indices for key, indices in groups.items() if not occurring.isdisjoint(indices)}
        if len(groups) > MAX_SLOTS_PER_INTERVAL:
            raise TooManyBands(f"{len(groups)} bands between {start} and {end}")
        fixed_prices = {}
        if fixed:
            inputs += [t for t in active + active_dynamic if t.is_local_energy_base()]
            fixed_prices = _fixed_share_means(fixed, inputs, groups, cells, start, end, vat_mode, rates, series)
            if not fixed_prices:
                flags[fixed.pk] = "fixed_share_unavailable"
        for key, indices in groups.items():
            if fixed and key not in fixed_prices:
                continue
            slot_flags = {}
            slot = _slot(
                indices, derived=fixed_prices.get(key), cells=cells, shaping=shaping, energy=energy, percentage=percentage,
                base=base, dynamic_energy=active_dynamic, base_dynamic=base_dynamic,
                dynamic=dynamic, position=position, flags=slot_flags, duration=durations.get(key),
                vat_mode=vat_mode, rate=rate,
            )
            # Keep the strongest warning per tariff for the interval. A missing
            # daytime base does not make a known night rate a partial total.
            for pk, reason in slot_flags.items():
                if reason != "dynamic_partial" or pk not in flags:
                    flags[pk] = reason
            if slot["categories"]:
                slot["partial"] = bool(slot_flags or missing or bandless)
                slots.append(slot)

    incomplete = [
        {"tariff_id": str(t.pk), "name": t.name, "reason": flags[t.pk]}
        for t in {t.pk: t for t in [*active_dynamic, *base_dynamic, *active]}.values() if t.pk in flags
    ]
    incomplete += [
        {"tariff_id": str(t.pk), "name": t.name, "reason": "no_bands"}
        for t in bandless
    ]

    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "vat_rate": _text(rate, Decimal("0.0001")) if with_vat else None,
        "missing_categories": missing,
        "incomplete": incomplete,
        "slots": slots,
    }


def _fixed_share_means(fixed, inputs, groups, cells, start, end, vat_mode, rates, series):
    """Interpolate and floor before averaging. Withhold the interval on any gap."""
    if not any(t.dynamic_source_id for t in inputs):
        # A static band's price is constant throughout its group. Resolve one
        # representative wall time, including for seasonal and weekend bands.
        result = {}
        price_at_slot = slot_pricer(
            inputs, EnergyType.LOCAL, {}, vat_mode, daily_vat_rate(rates, start), set(),
        )
        for key, indices in groups.items():
            month, weekday, part = cells.cells[indices[0]]
            prices = price_at_slot(datetime.combine(_REFERENCE_DATES[month, weekday], cells.starts[part]))
            if prices is None:
                return {}
            net, billed = prices
            result[key] = _Component(fixed, None, net, billed if vat_mode != VatMode.NOT_REGISTERED else None)
        return result

    if not _representable_quarter(start) and any(is_statutory_premium(t) for t in inputs):
        return {}
    by_cell = {index: key for key, indices in groups.items() for index in indices}
    totals = defaultdict(lambda: [Decimal(0), Decimal(0), 0])
    for begin, finish, prices in resolved_slots(
        inputs, EnergyType.LOCAL, vat_mode, rates, *period_window(start, end),
        split_at=cells.starts, series=series,
    ):
        if prices is None:
            return {}
        local = wall_clock(begin)
        cell = cells.index(local.month, local.weekday(), cells.part_of(local.time()))
        elapsed = (finish - begin) // timedelta.resolution
        entry = totals[by_cell[cell]]
        entry[0] += prices[0] * elapsed
        entry[1] += prices[1] * elapsed
        entry[2] += elapsed
    result = {}
    for key, (net, billed, elapsed) in totals.items():
        gross = billed / elapsed if vat_mode != VatMode.NOT_REGISTERED else None
        result[key] = _Component(fixed, None, net / elapsed, gross, None, _ONE)
    return result


def _slot(indices, *, derived, cells, shaping, energy, percentage, base, dynamic_energy, base_dynamic,
          dynamic, position, flags, duration, vat_mode, rate) -> dict:
    first = indices[0]
    bands = {t.pk: cells.band(t, first) for t in shaping}
    with_vat = vat_mode != VatMode.NOT_REGISTERED

    # A 0% band needs no reference, even if another band uses a dynamic grid price.
    if not any(bands[t.pk].percentage for t in percentage):
        base_dynamic = []
    # A fetched series is averaged over this slot's hours within the interval.
    means: dict = {}
    for tariff in {t.pk: t for t in [*dynamic_energy, *base_dynamic]}.values():
        mean, coverage = dynamic.mean(tariff, position, indices, duration)
        means[tariff.pk] = (mean, coverage)
        if mean is None:
            flags[tariff.pk] = "dynamic_no_data"
        elif coverage < _ONE:
            flags[tariff.pk] = "dynamic_partial"

    # A percentage needs the whole grid price. A stored band can have the
    # wrong value for its tariff mode if a write bypassed model validation.
    grid_prices = [(g, bands[g.pk].price_chf_per_kwh) for g in base]
    grid_prices.extend((g, means[g.pk][0]) for g in base_dynamic)
    net_base = gross_base = None
    if grid_prices and all(price is not None for _, price in grid_prices):
        net_base = sum((price for _, price in grid_prices), Decimal("0"))
        if vat_mode == VatMode.INCLUSIVE:
            gross_base = sum((with_input_vat(g, price, rate) for g, price in grid_prices), Decimal("0"))

    components = [derived] if derived else []
    for tariff in energy:
        net = bands[tariff.pk].price_chf_per_kwh
        if net is None:
            flags[tariff.pk] = "missing_band_price"
            continue
        components.append(_Component(tariff, bands[tariff.pk], net, gross_price(vat_mode, tariff, net, rate)))
    for tariff in dynamic_energy:
        mean, coverage = means[tariff.pk]
        if mean is not None:
            components.append(_Component(tariff, None, mean, gross_price(vat_mode, tariff, mean, rate), None, coverage))
    for tariff in percentage:
        band = bands[tariff.pk]
        share = band.percentage
        if share is None:
            flags[tariff.pk] = "missing_band_price"
            continue
        if not share:
            zero = Decimal("0")
            components.append(_Component(tariff, band, zero, zero if with_vat else None, share))
            continue
        if net_base is None:
            missing_dynamic = any(means[g.pk][0] is None for g in base_dynamic)
            flags[tariff.pk] = "dynamic_base" if missing_dynamic else "missing_grid_base"
            continue
        fraction = share / _HUNDRED
        net = net_base * fraction
        if vat_mode == VatMode.INCLUSIVE:
            gross = with_input_vat(tariff, percentage_base(tariff, net_base, gross_base) * fraction, rate)
        else:
            gross = gross_price(vat_mode, tariff, net, rate)
        components.append(_Component(tariff, band, net, gross, share))

    categories = []
    total_net = Decimal("0")
    total_gross = Decimal("0")
    for category in _CATEGORY_ORDER:
        rows = sorted(
            (row for row in components if row.tariff.category == category),
            key=lambda row: (row.tariff.name.lower(), str(row.tariff.pk)),
        )
        if not rows:
            continue
        sub_net = sum((row.net for row in rows), Decimal("0"))
        sub_gross = sum((row.gross for row in rows), Decimal("0")) if with_vat else None
        total_net += sub_net
        if with_vat:
            total_gross += sub_gross
        categories.append({
            "category": category,
            "net": _text(sub_net),
            "gross": _text(sub_gross),
            "components": [
                {
                    "tariff_id": str(row.tariff.pk),
                    "name": row.tariff.name,
                    "billing_mode": row.tariff.billing_mode,
                    "band_period_id": str(row.band.pk) if row.band is not None else None,
                    "net": _text(row.net),
                    "gross": _text(row.gross),
                    "percentage": None if row.share is None else format(row.share, "f"),
                    "base_net": _text(net_base) if row.share else None,
                    "dynamic": row.coverage is not None,
                    "coverage": _coverage_text(row.coverage),
                }
                for row in rows
            ],
        })

    rules = cells.rules(indices)
    return {
        "line": None,
        "net": _text(total_net),
        "gross": _text(total_gross) if with_vat else None,
        "categories": categories,
        "_rules": rules,
        "_signature": json.dumps(rules, sort_keys=True, separators=(",", ":")),
    }


def _assign_lines(intervals: list[dict]) -> list[dict]:
    """Name the lines: one per distinct "when", all-hours first, then by first appearance."""
    rules_by_signature: dict[str, list[dict]] = {}
    order: list[str] = []
    for interval in intervals:
        interval["slots"].sort(key=lambda slot: (
            slot["_rules"][0]["windows"][0]["from"], slot["_rules"][0]["months"][0],
            slot["_rules"][0]["weekdays"][0],
        ))
        for slot in interval["slots"]:
            if slot["_signature"] not in rules_by_signature:
                rules_by_signature[slot["_signature"]] = slot["_rules"]
                order.append(slot["_signature"])
    order.sort(key=lambda signature: 0 if _is_all_hours(rules_by_signature[signature]) else 1)

    keys = {signature: f"line-{number}" for number, signature in enumerate(order, start=1)}
    for interval in intervals:
        for slot in interval["slots"]:
            slot["line"] = keys[slot.pop("_signature")]
            del slot["_rules"]
        interval["slots"].sort(key=lambda slot: int(slot["line"].split("-")[1]))
    return [{"key": keys[signature], "rules": rules_by_signature[signature]} for signature in order]


def _fixed_fees(tariffs, *, vat_mode, rates, date_from, date_to) -> list[dict]:
    """Every fixed-fee series, never summed: each keeps its own unit and scope."""
    with_vat = vat_mode != VatMode.NOT_REGISTERED
    series: dict[tuple, list] = defaultdict(list)
    for tariff in tariffs:
        if tariff.billing_mode in _FEE_MODES:
            series[series_key(tariff)].append(tariff)

    boundaries = sorted(_vat_boundaries(rates)) if with_vat else []
    result = []
    for versions in series.values():
        ordered = sort_versions(versions)
        newest = ordered[-1]
        unit, scope = _FEE_MODES[newest.billing_mode]
        rows = []
        for tariff in ordered:
            if date_to is not None and tariff.valid_from > date_to:
                continue
            if date_from is not None and tariff.valid_to is not None and tariff.valid_to < date_from:
                continue
            cuts = [tariff.valid_from] + [
                day for day in boundaries
                if day > tariff.valid_from and (tariff.valid_to is None or day <= tariff.valid_to)
            ]
            for position, cut in enumerate(cuts):
                piece_end = cuts[position + 1] - timedelta(days=1) if position + 1 < len(cuts) else tariff.valid_to
                amount = _d(tariff.fixed_price_chf)
                rate = daily_vat_rate(rates, cut) if with_vat else None
                gross = gross_price(vat_mode, tariff, amount, rate) if with_vat else None
                rows.append({
                    "tariff_id": str(tariff.pk),
                    "split_key": tariff.split_key if scope == "community" else None,
                    "valid_from": cut.isoformat(),
                    "valid_to": piece_end.isoformat() if piece_end else None,
                    "amount_net": _text(amount, _FEE_STEP),
                    "amount_gross": _text(gross, _FEE_STEP),
                    "vat_rate": _text(rate, Decimal("0.0001")) if with_vat else None,
                })
        if not rows:
            continue
        result.append({
            "name": newest.name,
            "category": newest.category,
            "billing_mode": newest.billing_mode,
            "unit": unit,
            "scope": scope,
            # Older clients only know the series field. Only state a rule
            # here if it applies to every version returned for this range.
            "split_key": rows[0]["split_key"] if all(r["split_key"] == rows[0]["split_key"] for r in rows) else None,
            "versions": rows,
        })
    result.sort(key=lambda fee: (_CATEGORY_ORDER.index(fee["category"]), fee["name"].lower()))
    return result
