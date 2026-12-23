"""Read-only alternatives to the participant's own flat grid price."""

from datetime import date

from accounts.models import VatRate
from tariffs.pricing import is_active
from tariffs.reference.profiles import ANNUAL_KWH, variable_prices


def savings_prices(zev, start, end):
    """Offer a price only for complete periods. Never carry one year's rate into another."""
    rates = {}
    for year in range(start.year, end.year + 1):
        lo = max(start, date(year, 1, 1))
        hi = min(end, date(year, 12, 31))
        prices = variable_prices(zev.grid_operator_elcom_id, zev.postal_code, year)
        if not prices:
            return {}
        vat = VatRate.active_for_day(lo)
        if not vat or not is_active(vat, hi):
            return {}
        for key, rp in prices.items():
            rates.setdefault(key, {})[year] = rp * (1 + vat.rate) / 100
    return {
        key: rates[key] for key in ANNUAL_KWH
        if key in rates and len(rates[key]) == end.year - start.year + 1
    }


def price_option(key, rates):
    return {
        "source": key, "annual_kwh": ANNUAL_KWH[key],
        "prices": [{"year": year, "chf_per_kwh": format(price, "f")} for year, price in rates.items()],
    }
