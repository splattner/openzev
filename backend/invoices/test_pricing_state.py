"""Tests for tariff selection and the resolver's day and band caches."""

from datetime import date, datetime, timezone
from decimal import Decimal
from unittest import mock

import pytest

from metering.models import ReadingResolution

from tariffs import pricing
from tariffs.models import BillingMode, EnergyType, PeriodType, TariffCategory
from testing import factories

from .engine import TariffResolver

pytestmark = pytest.mark.django_db

JAN = date(2026, 1, 15)
JUN = date(2026, 6, 15)


def energy_tariff(zev, *, energy_type=EnergyType.GRID, valid_from=date(2026, 1, 1), valid_to=None):
    return factories.TariffFactory(
        zev=zev, category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
        energy_type=energy_type, valid_from=valid_from, valid_to=valid_to,
    )


def percentage_tariff(zev, *, percentage="25", energy_type=EnergyType.LOCAL):
    """A percentage-of-energy tariff with one flat band, or none at all.

    ``percentage=None`` leaves the tariff without any band — the equivalent of
    the old "unconfigured" state, now that the percentage lives on a band
    rather than on the tariff itself.
    """
    tariff = factories.TariffFactory(
        zev=zev, category=TariffCategory.LEVIES,
        billing_mode=BillingMode.PERCENTAGE_OF_ENERGY,
        energy_type=energy_type, valid_from=date(2026, 1, 1),
    )
    if percentage is not None:
        factories.TariffPeriodFactory(
            tariff=tariff, period_type=PeriodType.FLAT,
            price_chf_per_kwh=None, percentage=Decimal(percentage),
        )
    return tariff


# ---------------------------------------------------------------------------
# TariffResolver
# ---------------------------------------------------------------------------

def test_energy_and_percentage_tariffs_land_in_separate_buckets():
    zev = factories.ZevFactory()
    energy = energy_tariff(zev, energy_type=EnergyType.LOCAL)
    percentage = percentage_tariff(zev, energy_type=EnergyType.LOCAL)

    resolver = TariffResolver([energy, percentage])

    assert resolver.energy(EnergyType.LOCAL, JAN) == [energy]
    assert resolver.percentage(EnergyType.LOCAL, JAN) == [percentage]


def test_tariffs_are_separated_by_energy_type():
    zev = factories.ZevFactory()
    local = energy_tariff(zev, energy_type=EnergyType.LOCAL)
    grid = energy_tariff(zev, energy_type=EnergyType.GRID)

    resolver = TariffResolver([local, grid])

    assert resolver.energy(EnergyType.LOCAL, JAN) == [local]
    assert resolver.energy(EnergyType.GRID, JAN) == [grid]
    assert resolver.energy(EnergyType.FEED_IN, JAN) == []


def test_validity_is_evaluated_per_day_not_once():
    """The cache is keyed on the day too. Getting this wrong would price a
    whole period at whatever tariffs happened to be live on the first day."""
    zev = factories.ZevFactory()
    expiring = energy_tariff(zev, valid_to=date(2026, 3, 31))
    later = energy_tariff(zev, valid_from=date(2026, 4, 1))

    resolver = TariffResolver([expiring, later])

    assert resolver.energy(EnergyType.GRID, JAN) == [expiring]
    assert resolver.energy(EnergyType.GRID, JUN) == [later]


def test_repeated_lookups_return_the_same_answer():
    zev = factories.ZevFactory()
    tariff = energy_tariff(zev)

    resolver = TariffResolver([tariff])

    assert resolver.energy(EnergyType.GRID, JAN) == [tariff]
    assert resolver.energy(EnergyType.GRID, JAN) == [tariff]


def test_a_missing_band_is_memoised_like_a_found_one():
    # A tariff without bands bills 0; repeated readings must not resolve it again.
    tariff = energy_tariff(factories.ZevFactory())
    resolver = TariffResolver([tariff])
    ts = datetime(2026, 1, 15, 12, tzinfo=timezone.utc)

    with mock.patch("invoices.engine.resolve_band", wraps=pricing.resolve_band) as in_engine, \
            mock.patch.object(pricing, "resolve_band", wraps=pricing.resolve_band) as in_pricing:
        for _ in range(3):
            assert resolver.price_at(tariff, ts, reading_resolution=ReadingResolution.FIFTEEN_MIN) == (Decimal("0"), None)

    assert (in_engine.call_count, in_pricing.call_count) == (1, 0)


def test_a_percentage_tariff_without_a_percentage_is_ignored():
    """A half-configured surcharge would otherwise price everything at zero."""
    zev = factories.ZevFactory()
    unconfigured = percentage_tariff(zev, percentage=None)

    resolver = TariffResolver([unconfigured])

    assert resolver.percentage(EnergyType.LOCAL, JAN) == []


@pytest.mark.parametrize("billing_mode", [
    BillingMode.MONTHLY_FEE,
    BillingMode.YEARLY_FEE,
    BillingMode.PER_METERING_POINT_MONTHLY_FEE,
    BillingMode.PER_METERING_POINT_YEARLY_FEE,
    BillingMode.SHARED_MONTHLY_FEE,
    BillingMode.SHARED_YEARLY_FEE,
])
def test_fixed_fee_tariffs_are_not_bucketed_at_all(billing_mode):
    """They are billed once per period, not per reading, so the per-reading
    loops must never see them."""
    zev = factories.ZevFactory()
    fee = factories.TariffFactory(
        zev=zev, category=TariffCategory.METERING, billing_mode=billing_mode,
        fixed_price_chf=Decimal("5.00"), valid_from=date(2026, 1, 1),
    )

    resolver = TariffResolver([fee])

    assert resolver.energy(fee.energy_type, JAN) == []
    assert resolver.percentage(fee.energy_type, JAN) == []


def test_an_empty_tariff_list_resolves_to_nothing():
    resolver = TariffResolver([])

    assert resolver.energy(EnergyType.GRID, JAN) == []
    assert resolver.percentage(EnergyType.LOCAL, JAN) == []
