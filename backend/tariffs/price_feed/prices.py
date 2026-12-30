"""The marginal CHF price of one kWh. No allocation, meter or invoice inputs."""
from datetime import datetime, timedelta
from decimal import Decimal

from accounts.models import VatRate
from allocation.validity import active_during, civil_date, wall_clock
from tariffs.dynamic.models import DynamicPricePoint
from tariffs.models import ENERGY_BILLING_MODES, BillingMode, EnergyType, Tariff
from tariffs.periods import resolve_band
from tariffs.pricing import (
    DynamicSeries, QuarterlyRmpMissing, daily_vat_rate,
    fixed_share_price, fixed_share_inputs, gross_price, is_active, percentage_base, price_at, with_input_vat,
)
from zev.models import VatMode

STEP = timedelta(minutes=15)


def quarter_start(ts: datetime) -> datetime:
    return ts.replace(minute=ts.minute // 15 * 15, second=0, microsecond=0)


def _published_quarters(source_id, start, end, rows_by_source):
    """Index each full quarter by its sole covering point, preserving original RMP bounds."""
    first = quarter_start(start)
    until = quarter_start(end - timedelta(microseconds=1)) + STEP
    if rows_by_source is None or source_id not in rows_by_source:
        points = DynamicPricePoint.objects.filter(
            source_id=source_id, valid_from__lt=until, valid_to__gt=first,
        ).values_list("valid_from", "valid_to", "price_chf_per_kwh")
    else:
        points = rows_by_source[source_id].overlapping(first, until)
    quarters = {}
    for point in points:
        left, right, _ = point
        published = DynamicSeries([point])
        ts = max(first, quarter_start(left))
        while ts < min(right, until):
            # Even a second point covering only part of the quarter makes it ambiguous.
            if ts in quarters or left > ts or right < ts + STEP:
                quarters[ts] = None
            else:
                quarters[ts] = published
            ts += STEP
    return quarters


def _energy_price(tariff, ts, series, bands):
    if not tariff.dynamic_source_id:
        periods = bands[tariff]
        band = periods[0] if len(periods) == 1 else resolve_band(periods, ts)
        return band.price_chf_per_kwh if band else None

    start = quarter_start(ts)
    market = series[tariff.dynamic_source_id].get(start)
    if market is None:
        return None
    reference = series.get(tariff.rmp_source_id, {}).get(start)
    if tariff.rmp_source_id and reference is None:
        return None
    try:
        price, _ = price_at(tariff, start, series=market, rmp_series=reference)
        return price
    except QuarterlyRmpMissing:
        return None


def slot_pricer(active, component, series, mode, rate, invalid):
    """Select dependencies once per Swiss day. The returned function prices a slot as (net, billed) or None."""
    bands = {t: list(t.periods.all()) for t in active if not t.dynamic_source_id}
    selected = [t for t in active if t.energy_type == component]
    if any(t.billing_mode == BillingMode.SUPPLY_DEMAND for t in selected):
        return lambda ts: None
    fixed = next((t for t in selected if t.billing_mode == BillingMode.FIXED_SHARE), None)
    inputs = selected.copy()
    if fixed:
        feed_in, problem = fixed_share_inputs(fixed, active, {t.pk for t in bands if bands[t]})
        if problem:
            return lambda ts: None
        inputs.extend(feed_in)
    if not selected or any(t in invalid for t in inputs):
        return lambda ts: None

    percentages = [t for t in inputs if t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY]
    grid = [t for t in active if t.is_grid_component()] if fixed or percentages else []
    direct = [t for t in inputs if t.billing_mode == BillingMode.ENERGY]
    with_grid = list(dict.fromkeys(direct + grid))

    def price_at_slot(ts):
        shares = {}
        for tariff in percentages:
            band = resolve_band(bands[tariff], ts)
            if band is None or band.percentage is None:
                return None
            shares[tariff] = band.percentage / 100

        # A standalone 0% needs no grid base. Fixed share always needs both endpoints.
        needs_grid = fixed is not None or any(shares.values())
        if needs_grid and not grid:
            return None
        prices = {}
        for tariff in with_grid if needs_grid else direct:
            price = None if tariff in invalid else _energy_price(tariff, ts, series, bands)
            if price is None:
                return None
            prices[tariff] = price

        net = sum((prices[t] for t in grid), Decimal(0)) if needs_grid else Decimal(0)

        def total(vat):
            gross = net
            if needs_grid and vat == VatMode.INCLUSIVE:
                gross = sum(with_input_vat(t, prices[t], rate) for t in grid)
            for tariff, share in shares.items():
                prices[tariff] = percentage_base(tariff, net, gross) * share
            if fixed:
                reference = sum(prices[t] for t in feed_in)
                prices[fixed] = fixed_share_price(fixed, percentage_base(fixed, net, gross), reference)
            if vat == VatMode.NOT_REGISTERED:
                return sum(prices[t] for t in selected)
            return sum(gross_price(vat, t, prices[t], rate) for t in selected)

        net_price = total(VatMode.NOT_REGISTERED)
        return net_price, net_price if mode == VatMode.NOT_REGISTERED else total(mode)

    return price_at_slot


def price_slots(zev, component, vat, start, end):
    """Yield (start, end, Decimal or None) for a bounded UTC window [start, end)."""
    first, last = civil_date(start), civil_date(end - timedelta(microseconds=1))
    candidates = Tariff.objects.filter(
        zev=zev, billing_mode__in=ENERGY_BILLING_MODES,
        energy_type__in=[component, EnergyType.GRID, EnergyType.FEED_IN] if component == EnergyType.LOCAL
        else [component, EnergyType.GRID],
    ).select_related("dynamic_source", "rmp_source").prefetch_related("periods")
    tariffs = list(active_during(candidates, first, last))
    selected = [t for t in tariffs if t.energy_type == component]
    fixed = [t for t in selected if t.billing_mode == BillingMode.FIXED_SHARE]
    if fixed:
        tariffs = [t for t in tariffs if t in selected or t.is_grid_component() or any(t.is_feed_in_reference_for(f) for f in fixed)]
    elif any(t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY for t in selected):
        tariffs = [t for t in tariffs if t in selected or t.energy_type == EnergyType.GRID]
    else:
        tariffs = selected
    mode = zev.vat_mode if vat == "incl" else VatMode.NOT_REGISTERED
    rates = list(active_during(VatRate.objects.all(), first, last)) if mode != VatMode.NOT_REGISTERED else []

    for left, right, prices in resolved_slots(tariffs, component, mode, rates, start, end):
        yield left, right, prices[1] if prices else None


def published_series(tariffs, start, end, *, rows_by_source=None):
    """Index stored prices once per source for all slots in a display window."""
    series = {}
    for tariff in tariffs:
        for source_id in (tariff.dynamic_source_id, tariff.rmp_source_id):
            if source_id and source_id not in series:
                series[source_id] = _published_quarters(source_id, start, end, rows_by_source)

    return series


def resolved_slots(tariffs, component, mode, rates, start, end, *, split_at=(), series=None):
    """Yield (start, end, prices) with the (net, billed) prices of a slot, or None if any input is missing."""
    invalid = {t for t in tariffs if t._dynamic_source_errors() or t._feed_in_premium_errors()}
    if series is None:
        series = published_series(tariffs, start, end)

    # Walk UTC to visit both autumn hours. A wall-clock band boundary only
    # splits a quarter when it changes the requested price on this day.
    times = sorted(set(split_at) | {
        time for t in tariffs for p in t.periods.all() for time in (p.time_from, p.time_to) if time
    })
    day = None
    left = start
    while left < end:
        right = min(quarter_start(left) + STEP, end)
        local = wall_clock(left).replace(tzinfo=None)
        if day != local.date():
            day = local.date()
            active = [t for t in tariffs if is_active(t, day)]
            rate = daily_vat_rate(rates, day)
            price_at_slot = slot_pricer(active, component, series, mode, rate, invalid)
        prices = price_at_slot(left)
        segment = left
        for time in times:
            cut = left + (datetime.combine(local.date(), time) - local)
            if left < cut < right:
                next_prices = price_at_slot(cut)
                if next_prices != prices or time in split_at:
                    yield segment, cut, prices
                    segment, prices = cut, next_prices
        yield segment, right, prices
        left = right
