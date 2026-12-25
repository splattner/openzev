"""Parser for the VSE-compatible dynamic tariff response, schema v2.0.0."""

from __future__ import annotations

from decimal import Decimal

from .vse_v1 import DynamicTariffResponseError, ParsedSeries, _price, _read_series

TARIFF_TYPES = (
    "electricity", "grid", "metering", "national_fees", "regional_fees",
    "dso", "dso_complete", "integrated", "integrated_complete", "feed_in", "refund",
)
BILLABLE_UNIT = "CHF/kWh"


def _component_units(component: object, *, label: str) -> tuple[Decimal | None, set[str]]:
    """Pick the billable price out of one v2 tariff component, and report the rest.

    A v2 ``TariffTypeItem`` can carry ``base``/``energy``/``power``/
    ``reactive_energy`` at once — the same reason a v1 component is a *list*
    of ``{unit, value}`` rather than one price: an operator's example pairs a
    CHF/kWh energy price with a CHF/m base fee in the same interval. Only
    ``energy`` priced in CHF/kWh is billable here; ``base``/``power``/
    ``reactive_energy``, and an ``energy`` in any other unit, are collected
    rather than silently dropped — mirroring v1's ``_billable_value``, which
    exists for exactly this reason.
    """
    if component is None:
        return None, set()
    if not isinstance(component, dict):
        raise DynamicTariffResponseError(f"{label} is not a version 2 tariff component.")
    price: Decimal | None = None
    other_units: set[str] = set()
    for key in ("base", "energy", "power", "reactive_energy"):
        sub = component.get(key)
        if sub is None:
            continue
        if not isinstance(sub, dict):
            raise DynamicTariffResponseError(f"{label}.{key} is not a price.")
        unit = str(sub.get("unit") or "").strip()
        if key == "energy" and unit == BILLABLE_UNIT:
            price = _price(sub.get("value"), label=f"{label}.energy.value")
        elif unit:
            other_units.add(unit)
    return price, other_units


def parse_tariff_response(payload: object, *, tariff_type: str) -> ParsedSeries:
    """Read one version 2 response into price points for ``tariff_type``."""
    return _read_series(
        payload, tariff_type=tariff_type, tariff_types=TARIFF_TYPES, read_component=_component_units,
        demand_prefix="CHF/kW/", reactive="CHF/kVarh",
    )
