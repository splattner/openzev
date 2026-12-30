"""A deterministic load-shifting example with no database or account input."""

import json
from collections import Counter
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.core.management.base import BaseCommand
from django.core.serializers.json import DjangoJSONEncoder

from allocation.validity import DateWindow, period_window, wall_clock
from invoices.engine import TariffResolver
from invoices.pricing import GRID, LOCAL, BillableReading, EnergyRate, TariffTreatment
from invoices.replay import ConsumptionReplay
from metering.load_shifting import MAX_SHARE_PCT, QUARTER, compare_windows
from metering.models import ReadingResolution

START = date(2026, 1, 1)
END = date(2026, 1, 28)


class _FlatRates(TariffResolver):
    prices = {
        GRID: EnergyRate(UUID(int=1), Decimal("0.30"), None),
        LOCAL: EnergyRate(UUID(int=2), Decimal("0.10"), None),
    }

    def rates(self, energy_type, ts, day, *, reading_resolution):
        return (self.prices[energy_type],), ()


def _example():
    readings, demand, production = [], {}, {}
    ts, stop = period_window(START, END)
    while ts < stop:
        local = wall_clock(ts)
        own = Decimal("0.20") if 18 <= local.hour < 22 else Decimal("0.05")
        demand[ts] = own + Decimal("0.20")
        production[ts] = Decimal("0.50") if 11 <= local.hour < 15 else Decimal(0)
        readings.append(BillableReading(ts, local.date(), own, False, ReadingResolution.FIFTEEN_MIN))
        ts += QUARTER
    rates = _FlatRates([])
    treatments = {rate.tariff_id: TariffTreatment() for rate in rates.prices.values()}
    return ConsumptionReplay(readings, demand, production, rates, treatments, None, None)


class Command(BaseCommand):
    help = "Compare four synthetic weeks of purchases in Swiss time. No participant or stored readings."

    def add_arguments(self, parser):
        parser.add_argument("--share-pct", type=int, choices=range(1, MAX_SHARE_PCT + 1), default=MAX_SHARE_PCT)

    def handle(self, *args, **options):
        result = compare_windows(
            {START: _example()}, Counter(DateWindow(START, END).days()), START, END, options["share_pct"],
        )
        return json.dumps(
            {"synthetic": True, "behind_meter": False, "date_from": START, "date_to": END, **result},
            cls=DjangoJSONEncoder, indent=2,
        )
