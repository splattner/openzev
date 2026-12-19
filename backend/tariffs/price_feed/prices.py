"""The marginal CHF price of one kWh. No allocation, meter or invoice inputs."""
from datetime import datetime, timedelta
from decimal import Decimal

from accounts.models import VatRate
from allocation.validity import active_during, civil_date, wall_clock
from tariffs.dynamic.models import DynamicPricePoint
from tariffs.models import BillingMode, EnergyType, Tariff
from tariffs.periods import resolve_band
from tariffs.pricing import (
    DynamicSeries, QuarterlyRmpMissing, daily_vat_rate,
    gross_price, is_active, percentage_base, price_at, with_input_vat,
)
from zev.models import VatMode

STEP = timedelta(minutes=15)


def quarter_start(ts: datetime) -> datetime:
    return ts.replace(minute=ts.minute // 15 * 15, second=0, microsecond=0)


def _published_quarters(source_id, start, end):
    """Index each full quarter by its sole covering point, preserving original RMP bounds."""
    first = quarter_start(start)
    until = quarter_start(end - timedelta(microseconds=1)) + STEP
    points = DynamicPricePoint.objects.filter(
        source_id=source_id, valid_from__lt=until, valid_to__gt=first,
    ).values_list("valid_from", "valid_to", "price_chf_per_kwh")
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


def _energy_price(tariff, ts, series):
    if not tariff.dynamic_source_id:
        price, band = price_at(tariff, ts)
        return price if band is not None else None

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


def _slot_price(ts, tariffs, component, series, mode, rate, invalid):
    day = civil_date(ts)
    active = [t for t in tariffs if is_active(t, day)]
    selected = [t for t in active if t.energy_type == component]
    if not selected:
        return None

    shares = {}
    for tariff in selected:
        if tariff.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY:
            band = resolve_band(tariff.periods.all(), ts)
            if band is None or band.percentage is None:
                return None
            shares[tariff] = band.percentage / 100

    # A grid percentage never feeds its own base. A genuine 0% needs no base.
    base = []
    if any(shares.values()):
        base = [t for t in active if t.energy_type == EnergyType.GRID and t.billing_mode == BillingMode.ENERGY]
        if not base:
            return None

    prices = {}
    for tariff in dict.fromkeys(selected + base):
        if tariff in invalid:
            return None
        if tariff in shares:
            continue
        price = _energy_price(tariff, ts, series)
        if price is None:
            return None
        prices[tariff] = price

    net = sum((prices[t] for t in base), Decimal(0))
    gross = net
    if mode == VatMode.INCLUSIVE:
        gross = sum((with_input_vat(t, prices[t], rate) for t in base), Decimal(0))
    for tariff, share in shares.items():
        prices[tariff] = percentage_base(tariff, net, gross) * share

    if mode == VatMode.NOT_REGISTERED:
        return sum(prices[t] for t in selected)
    return sum(gross_price(mode, t, prices[t], rate) for t in selected)


def price_slots(zev, component, vat, start, end):
    """Yield (start, end, Decimal or None) for a bounded UTC window [start, end)."""
    first, last = civil_date(start), civil_date(end - timedelta(microseconds=1))
    candidates = Tariff.objects.filter(
        zev=zev, billing_mode__in=[BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY],
        energy_type__in=[component, EnergyType.GRID],
    ).select_related("dynamic_source", "rmp_source").prefetch_related("periods")
    tariffs = list(active_during(candidates, first, last))
    selected = [t for t in tariffs if t.energy_type == component]
    if not any(t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY for t in selected):
        tariffs = selected
    mode = zev.vat_mode if vat == "incl" else VatMode.NOT_REGISTERED
    rates = list(active_during(VatRate.objects.all(), first, last)) if mode != VatMode.NOT_REGISTERED else []

    invalid = {t for t in tariffs if t._dynamic_source_errors() or t._feed_in_premium_errors()}
    series = {}
    for tariff in tariffs:
        for source_id in (tariff.dynamic_source_id, tariff.rmp_source_id):
            if source_id and source_id not in series:
                series[source_id] = _published_quarters(source_id, start, end)

    # Walk UTC to visit both autumn hours. A wall-clock band boundary only
    # splits a quarter when it changes the requested price on this day.
    times = sorted({time for t in tariffs for p in t.periods.all() for time in (p.time_from, p.time_to) if time})
    left = start
    while left < end:
        right = min(quarter_start(left) + STEP, end)
        local = wall_clock(left).replace(tzinfo=None)
        rate = daily_vat_rate(rates, local.date())
        price = _slot_price(left, tariffs, component, series, mode, rate, invalid)
        segment = left
        for time in times:
            cut = left + (datetime.combine(local.date(), time) - local)
            if left < cut < right:
                next_price = _slot_price(cut, tariffs, component, series, mode, rate, invalid)
                if next_price != price:
                    yield segment, cut, price
                    segment, price = cut, next_price
        yield segment, right, price
        left = right
