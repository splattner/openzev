"""``TariffResolver.rates`` keeps a rate per tariff set and band key, or per instant once a dynamic
tariff takes part, and returns what a fresh resolver computes for the same instant."""
from contextlib import nullcontext
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from unittest import mock

import pytest

from metering.models import ReadingResolution

from allocation.validity import civil_date
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, PeriodType, Tariff, TariffCategory
from testing import factories

from .engine import InvoiceGenerationContext, TariffResolver

pytestmark = pytest.mark.django_db
START = date(2026, 1, 1)


def _instants(day: int, days: int):
    return [datetime(2026, 1, day, tzinfo=timezone.utc) + timedelta(minutes=15 * n) for n in range(days * 96)]


def _day_and_night(zev, field, day, night, **tariff):
    tariff = factories.TariffFactory(zev=zev, valid_from=START, **tariff)
    for band in ({"period_type": PeriodType.HIGH, "weekdays": "0,1,2,3,4", "time_from": time(6), "time_to": time(20),
                  field: Decimal(day)}, {"period_type": PeriodType.LOW, field: Decimal(night)}):
        factories.TariffPeriodFactory(tariff=tariff, **{"price_chf_per_kwh": None, **band})


@pytest.mark.parametrize("dynamic", [False, True])
def test_cached_rates_match_a_fresh_resolver_and_are_reused(dynamic):
    zev = factories.ZevFactory()
    # Day/night grid energy until 10 January, flat from the 11th: the set in force changes.
    _day_and_night(zev, "price_chf_per_kwh", "0.3", "0.2", energy_type=EnergyType.GRID, valid_to=date(2026, 1, 10))
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.25000", valid_from=date(2026, 1, 11))
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price="0.08000", valid_from=START)
    factories.percentage_tariff(zev, energy_type=EnergyType.LOCAL, percentage="25.00", valid_from=START)
    # A 0% night band resolves no grid base.
    _day_and_night(zev, "percentage", "12.50", "0", billing_mode=BillingMode.PERCENTAGE_OF_ENERGY,
                   energy_type=EnergyType.GRID, category=TariffCategory.LEVIES)
    if dynamic:
        source = DynamicTariffSource.objects.create(label="grid", url="https://example.invalid/tariffs",
                                                    api_version="v1_0_5", tariff_type="grid", tariff_name="vario")
        DynamicPricePoint.objects.bulk_create(
            DynamicPricePoint(source=source, valid_from=ts, valid_to=ts + timedelta(minutes=15),
                              price_chf_per_kwh=Decimal("0.10000") + Decimal(n) / 100000)
            for n, ts in enumerate(_instants(9, 16)))
        factories.TariffFactory(zev=zev, energy_type=EnergyType.GRID, valid_from=START, dynamic_source=source)
    tariffs = list(Tariff.objects.filter(zev=zev).prefetch_related("periods"))
    context = InvoiceGenerationContext.build(zev, START, date(2026, 1, 31))
    shared = TariffResolver(tariffs, context, input_vat_rate=Decimal("0.0810"))

    def check(instants):
        for ts in instants:
            for energy_type in (EnergyType.LOCAL, EnergyType.GRID, EnergyType.FEED_IN):
                fresh = TariffResolver(tariffs, context, input_vat_rate=Decimal("0.0810"))
                assert shared.rates(energy_type, ts, civil_date(ts), reading_resolution=ReadingResolution.FIFTEEN_MIN) == fresh.rates(energy_type, ts, civil_date(ts), reading_resolution=ReadingResolution.FIFTEEN_MIN)

    check(_instants(9, 9))
    # A week later every static band key repeats, so no static rate is computed again.
    with nullcontext() if dynamic else mock.patch.object(shared, "price_at", side_effect=AssertionError("recomputed")):
        check(_instants(18, 7))
