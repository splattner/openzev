"""Read-only comparison of configured per-kWh prices with annual ElCom examples."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from accounts.models import VatRate
from allocation.validity import active_during, period_window
from zev.grid_operators import load_grid_operators

from .display_pricing import display_grid_base_summary
from .models import ENERGY_BILLING_MODES, BillingMode, EnergyType, PeriodType, TariffCategory
from .periods import ALL_MONTHS, ALL_WEEKDAYS, months_of, weekdays_of
from .price_feed.prices import published_series, resolved_slots
from .pricing import is_active
from .reference.profiles import standard_profiles


def _constant(tariff):
    if tariff.billing_mode == BillingMode.FIXED_SHARE:
        return True
    bands = list(tariff.periods.all())
    if tariff.dynamic_source_id or len(bands) != 1:
        return False
    band = bands[0]
    return (
        band.period_type == PeriodType.FLAT and not band.time_from and not band.time_to
        and (tariff.billing_mode != BillingMode.ENERGY or band.price_chf_per_kwh is not None)
        and months_of(band) == ALL_MONTHS and weekdays_of(band) == ALL_WEEKDAYS
    )


def _input_problem(inputs):
    if not all(_constant(t) for t in inputs):
        return "varying"
    if any(t.category == TariffCategory.METERING for t in inputs):
        return "metering"
    if any(
        (p.price_chf_per_kwh if p.percentage is None else p.percentage) <= 0
        for t in inputs for p in t.periods.all()
    ):
        return "nonpositive"
    return None


def _day_prices(zev, day, vat, year_rates):
    """Use the price feed's complete Swiss day, including both hours at clock rollback."""
    start, end = period_window(day, day)
    first, last = date(day.year, 1, 1), date(day.year, 12, 31)
    tariffs = zev.tariffs.filter(billing_mode__in=ENERGY_BILLING_MODES).select_related(
        "dynamic_source", "rmp_source",
    ).prefetch_related("periods")
    year = list(active_during(tariffs, first, last))
    local = [t for t in year if t.energy_type == EnergyType.LOCAL and is_active(t, day)]
    fixed = next((t for t in local if t.billing_mode == BillingMode.FIXED_SHARE), None)
    inputs = [
        t for t in year if t.energy_type == EnergyType.LOCAL or t.is_grid_component()
        or (fixed and t.is_feed_in_reference_for(fixed))
    ]
    active = [t for t in inputs if is_active(t, day)]
    grid = [t for t in active if t.is_grid_component()]
    result = {
        "grid_names": [t.name for t in grid],
        "local_names": [t.name for t in local],
        "fixed_share": fixed is not None, "local_reviewable": False,
        "cap_percent": fixed.grid_price_cap_percent if fixed else None,
        "grid_base_rp": None, "grid_rp": None, "local_base_rp": None, "local_rp": None, "local_high_rp": None,
    }
    if any(t.billing_mode == BillingMode.SUPPLY_DEMAND for t in local):
        return result, "requires_allocation"
    if grid and all(_constant(t) for t in grid):
        result["grid_base_rp"] = display_grid_base_summary(grid, as_of=day).price_chf_per_kwh * 100
    if vat is None:
        return result, "vat"
    series = published_series(active, start, end)

    def rates(component):
        prices = []
        for _, _, pair in resolved_slots(active, component, zev.vat_mode, [vat], start, end, series=series):
            if pair is None:
                return []
            prices.append(pair)
        return prices

    # Use the contract percentage base (direct grid lines only), not the entire grid bill.
    grids = [billed * 100 for _, billed in rates(EnergyType.GRID)]
    if grids and min(grids) == max(grids):
        result["grid_rp"] = grids[0]
    local_pairs = rates(EnergyType.LOCAL)
    if not local_pairs or not any(t.is_local_energy_base() for t in local):
        return result, "missing"

    prices = [billed * 100 for _, billed in local_pairs]
    result.update(local_rp=min(prices), local_high_rp=max(prices))
    # A direct local rate can be checked on its own. Shares require every
    # applicable grid and feed-in input, even on a day with a uniform result.
    independent = all(t.billing_mode == BillingMode.ENERGY for t in local)
    dependencies = local if independent else active
    if all(_constant(t) for t in dependencies):
        result["local_base_rp"] = local_pairs[0][0] * 100
    if min(prices) <= 0:
        return result, "nonpositive"
    if independent:
        result["local_reviewable"] = _input_problem(local) is None
    if not grids or not any(t.category == TariffCategory.ENERGY for t in grid):
        return result, "missing"
    if min(grids) <= 0:
        return result, "nonpositive"
    if problem := _input_problem(active):
        return result, problem

    result["local_reviewable"] = True
    if len(year_rates) != 1 or any(not is_active(t, first) or not is_active(t, last) for t in [*inputs, vat]):
        return result, "changing"
    return result, "ready"


def _rp(value):
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def _comparison(code, profile, vat, prices, status):
    row = {
        "code": code, "annual_kwh": profile.annual_kwh, "total_net_rp": profile.total,
        "meter_net_rp": profile.meter, "annual_net_chf": profile.annual_chf,
        "variable_net_rp": profile.variable, "variable_rp": None, "total_rp": None,
        "example_rp": None, "local_percent": None, "grid_difference_rp": None, "review": None,
    }
    if vat is None:
        return row
    variable = profile.variable * (1 + vat.rate)
    total = profile.total * (1 + vat.rate)
    example = total * Decimal("0.80")
    row.update(variable_rp=variable, total_rp=total, example_rp=example)
    local = prices["local_rp"]
    if status == "ready":
        row.update(
            local_percent=(local * 100 / variable).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP),
            grid_difference_rp=_rp(prices["grid_rp"]) - _rp(variable),
        )
    if prices["local_reviewable"]:
        # Compare displayed rates at 0.001 Rp/kWh before rounding any ratio.
        if _rp(local) > _rp(total):
            row["review"] = "total"
        elif _rp(local) > _rp(example):
            row["review"] = "example"
        elif _rp(local) > _rp(variable):
            row["review"] = "variable"
    return row


def advisory(zev, day):
    operator = zev.grid_operator_elcom_id
    profiles = standard_profiles(operator, zev.postal_code, day.year)
    result = {
        "as_of": day, "operator_id": operator, "operator_name": "", "municipality_id": None,
        "vat_mode": zev.vat_mode, "vat_percent": None, "prices": None, "profiles": [], "status": "unavailable",
    }
    if not profiles:
        return result
    try:
        names = [row["name"] for row in load_grid_operators()["operators"] if row["id"] == operator]
    except (OSError, ValueError, KeyError, TypeError):
        return result
    if len(names) != 1:
        return result
    year_rates = list(active_during(VatRate.objects.all(), date(day.year, 1, 1), date(day.year, 12, 31)))
    rates = [rate for rate in year_rates if is_active(rate, day)]
    vat = rates[0] if len(rates) == 1 else None
    prices, status = _day_prices(zev, day, vat, year_rates)
    result.update(
        operator_name=names[0], municipality_id=next(iter(profiles.values())).municipality_id,
        vat_percent=vat.rate * 100 if vat else None, prices=prices, status=status,
        profiles=[_comparison(code, profile, vat, prices, status) for code, profile in profiles.items()],
    )
    return result
