"""Test dynamic prices through DynamicSeries, TariffResolver and invoice generation.

A static tariff with no price bands bills zero. A missing required price
in a dynamic series must raise an error.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import NamedTuple

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import VatRate
from allocation.errors import AllocationError
from allocation.validity import period_window
from metering.testing import confirmed_import
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from tariffs.dynamic import protocol
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
from tariffs.dynamic.fetch import BilledPriceChanged, store_points
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource
from tariffs.dynamic.vse_v1 import PricePoint
from tariffs.models import (
    BillingMode, EnergyType, FeedInPricingMode, FeedInRole, PeriodType, Tariff, TariffCategory, TariffPeriod,
)
from tariffs.price_feed.prices import price_slots
from tariffs.pricing import DynamicSeries
from testing import factories
from testing.helpers import clear_vat_rates
from zev.models import MeteringPoint, MeteringPointType, VatMode

from .engine import (
    DynamicPriceGapError,
    DynamicTariffError,
    InvoiceGenerationContext,
    QuarterlyRmpMissingError,
    TariffResolver,
    generate_invoice,
    preflight_invoice_generation,
)
from .readiness import compute_readiness

pytestmark = pytest.mark.django_db

UTC = timezone.utc


def make_source(**overrides) -> DynamicTariffSource:
    defaults = {
        "label": "Groupe E vario — grid",
        "url": "https://api.tariffs.groupe-e.ch/v2/tariffs",
        "api_version": "v1_0_5",
        "tariff_type": "grid",
        "tariff_name": "vario",
    }
    return DynamicTariffSource.objects.create(**{**defaults, **overrides})


def store(source, valid_from, price, *, minutes=15):
    DynamicPricePoint.objects.create(
        source=source, valid_from=valid_from, valid_to=valid_from + timedelta(minutes=minutes),
        price_chf_per_kwh=Decimal(price),
    )


def dynamic_tariff(zev, source, **overrides) -> Tariff:
    defaults = {
        "zev": zev, "name": "Grid usage (dynamic)", "category": TariffCategory.GRID_FEES,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.GRID,
        "valid_from": date(2026, 1, 1), "dynamic_source": source,
    }
    return Tariff.objects.create(**{**defaults, **overrides})


# ---------------------------------------------------------------------------
# DynamicSeries
# ---------------------------------------------------------------------------

class TestDynamicSeries:
    def test_a_timestamp_inside_an_interval_resolves_to_its_price(self):
        source = make_source()
        store(source, datetime(2026, 2, 1, 10, tzinfo=UTC), "0.11300")

        series = DynamicSeries.load(source.pk)

        assert series.price_at(datetime(2026, 2, 1, 10, 0, tzinfo=UTC)) == Decimal("0.11300")
        assert series.price_at(datetime(2026, 2, 1, 10, 14, tzinfo=UTC)) == Decimal("0.11300")

    def test_the_interval_end_is_exclusive(self):
        source = make_source()
        store(source, datetime(2026, 2, 1, 10, tzinfo=UTC), "0.11300")
        store(source, datetime(2026, 2, 1, 10, 15, tzinfo=UTC), "0.22200")

        series = DynamicSeries.load(source.pk)

        assert series.price_at(datetime(2026, 2, 1, 10, 15, tzinfo=UTC)) == Decimal("0.22200")

    def test_a_gap_resolves_to_none(self):
        source = make_source()
        store(source, datetime(2026, 2, 1, 10, tzinfo=UTC), "0.1")
        store(source, datetime(2026, 2, 1, 12, tzinfo=UTC), "0.1")

        series = DynamicSeries.load(source.pk)

        assert series.price_at(datetime(2026, 2, 1, 11, tzinfo=UTC)) is None

    def test_before_the_first_point_or_after_the_last_resolves_to_none(self):
        source = make_source()
        store(source, datetime(2026, 2, 1, 10, tzinfo=UTC), "0.1")

        series = DynamicSeries.load(source.pk)

        assert series.price_at(datetime(2026, 2, 1, 9, tzinfo=UTC)) is None
        assert series.price_at(datetime(2026, 2, 1, 11, tzinfo=UTC)) is None

    def test_an_empty_series_resolves_everything_to_none(self):
        source = make_source()

        series = DynamicSeries.load(source.pk)

        assert series.price_at(datetime(2026, 2, 1, 10, tzinfo=UTC)) is None

    def test_a_negative_price_resolves_correctly(self):
        # 22 of 96 intervals were negative on the Groupe E day recorded in
        # testdata — this is the mechanism, not an edge case.
        source = make_source()
        store(source, datetime(2026, 2, 1, 12, tzinfo=UTC), "-0.05430")

        series = DynamicSeries.load(source.pk)

        assert series.price_at(datetime(2026, 2, 1, 12, 0, tzinfo=UTC)) == Decimal("-0.05430")

    def test_a_bounded_load_ignores_history_outside_the_invoice_period(self):
        source = make_source()
        store(source, datetime(2025, 1, 1, 10, tzinfo=UTC), "9.00000")
        store(source, datetime(2026, 2, 1, 10, tzinfo=UTC), "0.20000")

        series = DynamicSeries.load(
            source.pk,
            start=datetime(2026, 2, 1, tzinfo=UTC),
            end=datetime(2026, 3, 1, tzinfo=UTC),
        )

        assert series.price_at(datetime(2025, 1, 1, 10, tzinfo=UTC)) is None
        assert series.price_at(datetime(2026, 2, 1, 10, tzinfo=UTC)) == Decimal("0.20000")


# ---------------------------------------------------------------------------
# TariffResolver.price_at
# ---------------------------------------------------------------------------

class TestPriceAt:
    def _context(self, zev):
        return InvoiceGenerationContext.build(zev, date(2026, 1, 1), date(2026, 1, 31))

    def test_a_static_tariff_resolves_as_before_and_reports_its_band(self):
        zev = factories.ZevFactory()
        tariff = factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.20000")
        resolver = TariffResolver([tariff], self._context(zev))

        price, period = resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

        assert price == Decimal("0.20000")
        assert period is not None

    def test_a_static_tariff_with_no_bands_bills_zero_without_raising(self):
        # Unrelated, existing behaviour — must survive the dynamic branch
        # being added beside it.
        zev = factories.ZevFactory()
        tariff = factories.TariffFactory(
            zev=zev, category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID, valid_from=date(2026, 1, 1),
        )
        resolver = TariffResolver([tariff], self._context(zev))

        price, period = resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

        assert price == Decimal("0")
        assert period is None

    def test_a_dynamic_tariff_resolves_from_its_series_and_reports_no_band(self):
        zev = factories.ZevFactory()
        source = make_source()
        store(source, datetime(2026, 1, 5, 10, tzinfo=UTC), "-0.05430")
        tariff = dynamic_tariff(zev, source)
        resolver = TariffResolver([tariff], self._context(zev))

        price, period = resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

        assert price == Decimal("-0.05430")
        assert period is None

    def test_a_dynamic_tariff_with_a_gap_raises_instead_of_billing_zero(self):
        zev = factories.ZevFactory()
        source = make_source()
        # Nothing stored at all: the series is empty.
        tariff = dynamic_tariff(zev, source)
        resolver = TariffResolver([tariff], self._context(zev))

        with pytest.raises(DynamicPriceGapError) as caught:
            resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

        assert tariff.name in str(caught.value)
        assert "2026-01-05T10:00:00" in str(caught.value)

    def test_the_series_is_loaded_once_per_context_not_per_lookup(self):
        # The point of caching on InvoiceGenerationContext: a batch shares one
        # context across every participant in the ZEV-period.
        zev = factories.ZevFactory()
        source = make_source()
        store(source, datetime(2026, 1, 5, 10, tzinfo=UTC), "0.1", minutes=60)
        tariff = dynamic_tariff(zev, source)
        context = self._context(zev)
        resolver = TariffResolver([tariff], context)

        resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)
        first = context.dynamic_series(source.pk)
        resolver.price_at(tariff, datetime(2026, 1, 5, 10, 5, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)
        second = context.dynamic_series(source.pk)

        assert first is second

    def test_pricing_a_dynamic_tariff_without_a_context_is_refused_clearly(self):
        zev = factories.ZevFactory()
        tariff = dynamic_tariff(zev, make_source())
        resolver = TariffResolver([tariff])  # no generation_context

        with pytest.raises(ValueError, match="generation_context"):
            resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

    def test_a_minimum_price_floors_a_fetched_price_below_it(self):
        zev = factories.ZevFactory()
        source = make_source(tariff_type="feed_in", tariff_name="")
        store(source, datetime(2026, 1, 5, 10, tzinfo=UTC), "0.05000")
        tariff = dynamic_tariff(
            zev, source, energy_type=EnergyType.FEED_IN,
            minimum_price_chf_per_kwh=Decimal("0.08000"),
        )
        resolver = TariffResolver([tariff], self._context(zev))

        price, period = resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

        assert price == Decimal("0.08000")
        assert period is None

    def test_a_minimum_price_does_not_lower_a_fetched_price_above_it(self):
        zev = factories.ZevFactory()
        source = make_source(tariff_type="feed_in", tariff_name="")
        store(source, datetime(2026, 1, 5, 10, tzinfo=UTC), "0.12000")
        tariff = dynamic_tariff(
            zev, source, energy_type=EnergyType.FEED_IN,
            minimum_price_chf_per_kwh=Decimal("0.08000"),
        )
        resolver = TariffResolver([tariff], self._context(zev))

        price, _period = resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)

        assert price == Decimal("0.12000")

    def test_a_gap_still_raises_even_with_a_minimum_price_set(self):
        # A floor is a floor under the fetched price, not a fallback when the
        # fetched price is missing — those are different failure modes.
        zev = factories.ZevFactory()
        source = make_source(tariff_type="feed_in", tariff_name="")
        tariff = dynamic_tariff(
            zev, source, energy_type=EnergyType.FEED_IN,
            minimum_price_chf_per_kwh=Decimal("0.08000"),
        )
        resolver = TariffResolver([tariff], self._context(zev))

        with pytest.raises(DynamicPriceGapError):
            resolver.price_at(tariff, datetime(2026, 1, 5, 10, tzinfo=UTC), reading_resolution=ReadingResolution.FIFTEEN_MIN)


# ---------------------------------------------------------------------------
# generate_invoice — end-to-end
# ---------------------------------------------------------------------------

class TestDynamicInvoiceGeneration:
    def _billed_participant(self, source_prices):
        """A participant with one grid consumption reading per price given."""
        participant = factories.ParticipantFactory(valid_from=date(2026, 1, 1))
        zev = participant.zev
        mp = factories.MeteringPointFactory(zev=zev)
        factories.MeteringPointAssignmentFactory(
            metering_point=mp, participant=participant, valid_from=date(2026, 1, 1),
        )
        source = make_source()
        for ts, price in source_prices:
            store(source, ts, price)
        dynamic_tariff(zev, source)
        return participant, mp, source

    def test_grid_consumption_is_billed_at_the_fetched_price(self):
        participant, mp, _source = self._billed_participant([
            (datetime(2026, 1, 15, 10, 0, tzinfo=UTC), "0.30000"),
            (datetime(2026, 1, 15, 10, 15, tzinfo=UTC), "0.10000"),
        ])
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 15, 10, 0, tzinfo=UTC),
            energy_kwh=Decimal("10.0"), direction=ReadingDirection.IN,
        )
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 15, 10, 15, tzinfo=UTC),
            energy_kwh=Decimal("10.0"), direction=ReadingDirection.IN,
        )

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        assert invoice.total_grid_kwh == Decimal("20.0000")
        # 10 * 0.30 + 10 * 0.10 = 4.00 CHF — same arithmetic as the HT/NT test,
        # with a fetched price standing in for a band.
        assert invoice.subtotal_chf == Decimal("4.00")
        item = invoice.items.get()
        assert item.unit_price_chf == Decimal("0.20000")
        assert "verbrauchsgewichteter dynamischer Durchschnittspreis" in item.description

    def test_a_negative_fetched_price_credits_the_participant(self):
        participant, mp, _source = self._billed_participant([
            (datetime(2026, 1, 15, 12, 0, tzinfo=UTC), "-0.05430"),
        ])
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=UTC),
            energy_kwh=Decimal("10.0"), direction=ReadingDirection.IN,
        )

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        assert invoice.subtotal_chf == Decimal("-0.54")

    def test_a_gap_in_the_series_refuses_the_whole_invoice(self):
        # One unpriced reading is enough: billing the rest at the right price
        # and this one at zero would still be a wrong invoice.
        participant, mp, _source = self._billed_participant([
            (datetime(2026, 1, 15, 10, 0, tzinfo=UTC), "0.20000"),
        ])
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 15, 10, 0, tzinfo=UTC),
            energy_kwh=Decimal("10.0"), direction=ReadingDirection.IN,
        )
        # This reading falls outside the one interval stored above.
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 20, 8, 0, tzinfo=UTC),
            energy_kwh=Decimal("5.0"), direction=ReadingDirection.IN,
        )

        with pytest.raises(DynamicPriceGapError):
            generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        assert not participant.invoices.exists()

    def test_a_percentage_tariff_on_a_dynamic_grid_rate_follows_the_series(self):
        # The percentage base sums every active GRID energy tariff at the
        # timestamp — a dynamic one has to flow into that sum for free.
        participant, mp, source = self._billed_participant([
            (datetime(2026, 1, 15, 10, 0, tzinfo=UTC), "0.20000"),
        ])
        zev = participant.zev
        levy = factories.TariffFactory(
            zev=zev, category=TariffCategory.LEVIES,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=levy, period_type=PeriodType.FLAT, percentage=Decimal("50"),
        )
        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 15, 10, 0, tzinfo=UTC),
            energy_kwh=Decimal("10.0"), direction=ReadingDirection.IN,
        )

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        # Grid: 10 * 0.20 = 2.00. Levy: 50% of 0.20 * 10 = 1.00. Total 3.00.
        assert invoice.subtotal_chf == Decimal("3.00")

    @pytest.mark.parametrize(("price", "expected_amount"), [
        ("0.17700", "-1.42"),
        ("-0.05430", "0.43"),
    ])
    def test_feed_in_export_uses_the_signed_fetched_price(self, price, expected_amount):
        participant = factories.ParticipantFactory(valid_from=date(2026, 1, 1))
        zev = participant.zev
        consumption_mp = factories.MeteringPointFactory(zev=zev)
        production_mp = factories.MeteringPointFactory(
            zev=zev, meter_type=factories.MeteringPointType.PRODUCTION,
        )
        factories.MeteringPointAssignmentFactory(
            metering_point=consumption_mp, participant=participant, valid_from=date(2026, 1, 1),
        )
        factories.MeteringPointAssignmentFactory(
            metering_point=production_mp, participant=participant, valid_from=date(2026, 1, 1),
        )
        source = make_source(
            tariff_type="feed_in", tariff_name="", label="Example feed-in", api_version="v1_0_5",
            request_mode="exact_url", supports_range=False,
            url="https://api.bkw.ch/api/dyntariffs/v1/Tariffs/energyreturn",
        )
        store(source, datetime(2026, 1, 15, 12, 0, tzinfo=UTC), price)
        dynamic_tariff(
            zev, source, name="Feed-in (dynamic)", category=TariffCategory.ENERGY,
            energy_type=EnergyType.FEED_IN,
        )
        # All production exported: no consumption at the same instant.
        MeterReading.objects.create(
            metering_point=production_mp, timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=UTC),
            energy_kwh=Decimal("8.0"), direction=ReadingDirection.OUT,
        )

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        assert invoice.items.get(item_type="feed_in").total_chf == Decimal(expected_amount)
        assert invoice.subtotal_chf == Decimal(expected_amount)

    def test_feed_in_export_is_credited_at_the_minimum_when_the_fetched_price_is_lower(self):
        participant = factories.ParticipantFactory(valid_from=date(2026, 1, 1))
        zev = participant.zev
        production_mp = factories.MeteringPointFactory(
            zev=zev, meter_type=factories.MeteringPointType.PRODUCTION,
        )
        factories.MeteringPointAssignmentFactory(
            metering_point=production_mp, participant=participant, valid_from=date(2026, 1, 1),
        )
        source = make_source(
            tariff_type="feed_in", tariff_name="", label="Example feed-in", api_version="v1_0_5",
            request_mode="exact_url", supports_range=False,
            url="https://api.bkw.ch/api/dyntariffs/v1/Tariffs/energyreturn",
        )
        store(source, datetime(2026, 1, 15, 12, 0, tzinfo=UTC), "0.05000")
        dynamic_tariff(
            zev, source, name="Feed-in (dynamic)", category=TariffCategory.ENERGY,
            energy_type=EnergyType.FEED_IN, minimum_price_chf_per_kwh=Decimal("0.08000"),
        )
        MeterReading.objects.create(
            metering_point=production_mp, timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=UTC),
            energy_kwh=Decimal("8.0"), direction=ReadingDirection.OUT,
        )

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        # A credit at the 0.08 CHF/kWh floor, not the fetched 0.05: 8 * 0.08 = 0.64.
        assert invoice.subtotal_chf == Decimal("-0.64")


# ---------------------------------------------------------------------------
# Statutory premium (feed-in premium spec §10)
# ---------------------------------------------------------------------------

class SpecReading(NamedTuple):
    ts: datetime
    kwh: str
    spot: str
    rate: str  # spot + premium


#: PV < 30 kW, minimum 0.06000. RMP(Q1) 0.04210 gives a 0.01790 premium;
#: RMP(Q2) 0.06350 gives none.
QUARTER_BOUNDARY = datetime(2027, 3, 31, 22, tzinfo=UTC)
SPEC_READINGS = (
    SpecReading(datetime(2027, 3, 31, 10, tzinfo=UTC), "3.2500", "0.02350", "0.04140"),
    SpecReading(datetime(2027, 3, 31, 10, 15, tzinfo=UTC), "3.4100", "-0.01200", "0.00590"),
    SpecReading(datetime(2027, 3, 31, 10, 30, tzinfo=UTC), "3.3800", "-0.03875", "-0.02085"),
    SpecReading(datetime(2027, 3, 31, 21, 45, tzinfo=UTC), "0.4000", "0.09120", "0.10910"),
    SpecReading(QUARTER_BOUNDARY, "0.3500", "0.08870", "0.08870"),
    SpecReading(datetime(2027, 4, 1, 10, tzinfo=UTC), "3.6200", "0.01510", "0.01510"),
    SpecReading(datetime(2027, 4, 1, 10, 15, tzinfo=UTC), "3.7000", "-0.00525", "-0.00525"),
)
PERIOD = (date(2027, 3, 31), date(2027, 4, 1))
BILLING_PATHS = ("preflight", "generate")


def bill(path, participant):
    if path == "preflight":
        preflight_invoice_generation(participant.zev, *PERIOD)
    else:
        generate_invoice(participant, *PERIOD)


@pytest.fixture
def stored_market_inputs():
    """The spec example as stored price series, metered by one producer."""
    participant = factories.ParticipantFactory(valid_from=date(2027, 1, 1))
    mp = factories.MeteringPointFactory(zev=participant.zev, meter_type=MeteringPointType.PRODUCTION)
    factories.MeteringPointAssignmentFactory(
        metering_point=mp, participant=participant, valid_from=date(2027, 1, 1),
    )
    market = DynamicTariffSource(
        label="Synthetic BFE day-ahead prices", url="https://example.invalid/bfe-market-prices",
        api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN, enabled=True,
    )
    # A full instance restore can insert a reserved source without model validation.
    DynamicTariffSource.objects.bulk_create([market])
    rmp = make_source(
        api_version=DynamicApiVersion.BFE_RMP, tariff_type=EnergyType.FEED_IN,
        url=QUARTERLY_URL, tariff_name="pv",
    )
    DynamicPricePoint.objects.bulk_create([
        DynamicPricePoint(
            source=rmp, valid_from=datetime(2026, 12, 31, 23, tzinfo=UTC), valid_to=QUARTER_BOUNDARY,
            price_chf_per_kwh=Decimal("0.04210"),
        ),
        DynamicPricePoint(
            source=rmp, valid_from=QUARTER_BOUNDARY, valid_to=datetime(2027, 6, 30, 22, tzinfo=UTC),
            price_chf_per_kwh=Decimal("0.06350"),
        ),
    ])
    for reading in SPEC_READINGS:
        store(market, reading.ts, reading.spot)
        MeterReading.objects.create(
            metering_point=mp, timestamp=reading.ts, energy_kwh=Decimal(reading.kwh),
            direction=ReadingDirection.OUT,
        )
    tariff = dynamic_tariff(
        participant.zev, market, category=TariffCategory.ENERGY,
        feed_in_settlement_confirmed=True,
        energy_type=EnergyType.FEED_IN, feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM,
        rmp_source=rmp, minimum_price_chf_per_kwh=Decimal("0.06000"),
    )
    return participant, tariff


@pytest.fixture
def premium_invoice_inputs(stored_market_inputs, monkeypatch):
    """Exercise the settlement calculation only in tests that explicitly request it."""
    monkeypatch.setattr(protocol, "BFE_MARKET_BILLING_RELEASED", True)
    return stored_market_inputs


@pytest.mark.parametrize("premium", [True, False])
def test_restored_market_prices_cannot_enable_billing(stored_market_inputs, admin_client, premium):
    participant, tariff = stored_market_inputs
    if premium:
        factories.TariffFactory(zev=participant.zev, billing_mode=BillingMode.SUPPLY_DEMAND)
    if not premium:
        tariff.feed_in_pricing_mode = FeedInPricingMode.FLOOR
        tariff.rmp_source = None
        tariff.minimum_price_chf_per_kwh = None
        tariff.save()

    for error in generation_errors(admin_client, participant, PERIOD):
        assert error["code"] == "bfe_market_billing_unavailable"
        assert error["source_id"] == str(tariff.dynamic_source_id)
    with pytest.raises(DynamicTariffError, match="has not been released"):
        generate_invoice(participant, *PERIOD, preview=True)


def test_restored_draft_with_market_evidence_cannot_be_approved(stored_market_inputs, admin_client, monkeypatch):
    participant, tariff = stored_market_inputs
    with monkeypatch.context() as staging:
        staging.setattr(protocol, "BFE_MARKET_BILLING_RELEASED", True)
        draft = generate_invoice(participant, *PERIOD)
    # Even retiring the source and changing the live tariff cannot release a draft.
    DynamicTariffSource.objects.filter(pk=tariff.dynamic_source_id).update(enabled=False)
    Tariff.objects.filter(pk=tariff.pk).update(
        dynamic_source=tariff.rmp_source, rmp_source=None, feed_in_pricing_mode=FeedInPricingMode.FLOOR,
    )
    steps = compute_readiness(participant.zev, *PERIOD)["steps"]
    approval = next(step for step in steps if step["key"] == "approved")
    assert approval["detail_data"]["price_issues"] == ["bfe_market_billing_unavailable"]
    url = f"/api/v1/invoices/invoices/{draft.pk}/"
    assert "approve" not in admin_client.get(url).data["allowed_actions"]
    response = admin_client.post(url + "approve/")
    assert response.status_code == 400
    assert response.data["code"] == "bfe_market_billing_unavailable"
    batch = admin_client.post("/api/v1/invoices/invoices/approve-all/", {
        "zev_id": str(participant.zev_id), "period_start": str(PERIOD[0]), "period_end": str(PERIOD[1]),
    }, format="json")
    assert batch.data["approved"] == 0
    assert batch.data["blocked"][0]["code"] == "bfe_market_billing_unavailable"
    draft.refresh_from_db()
    assert draft.status == "draft" and draft.approved_at is None


@pytest.mark.parametrize("enabled", [True, False])
def test_statutory_premium_reproduces_the_spec_and_retains_both_sources(premium_invoice_inputs, enabled):
    participant, tariff = premium_invoice_inputs
    if not enabled:
        DynamicTariffSource.objects.filter(pk=tariff.dynamic_source_id).update(enabled=False)
        tariff.refresh_from_db()
    resolver = TariffResolver([tariff], InvoiceGenerationContext.build(participant.zev, *PERIOD))
    for reading in SPEC_READINGS:
        assert resolver.price_at(tariff, reading.ts, reading_resolution=ReadingResolution.FIFTEEN_MIN) == (Decimal(reading.rate), None)

    preflight_invoice_generation(participant.zev, *PERIOD)
    invoice = generate_invoice(participant, *PERIOD)
    assert invoice.total_feed_in_kwh == Decimal("18.1100")
    assert invoice.items.get().total_chf == Decimal("-0.19")
    assert set(invoice.dynamic_evidence.values_list("source_id", flat=True)) == {
        tariff.dynamic_source_id, tariff.rmp_source_id,
    }


@pytest.mark.parametrize("path", BILLING_PATHS)
@pytest.mark.parametrize("reference_from", [
    pytest.param(None, id="missing"),
    pytest.param(datetime(2027, 2, 28, 23, tzinfo=UTC), id="one-month"),
])
def test_quarterly_reference_must_cover_the_quarter(premium_invoice_inputs, path, reference_from):
    participant, tariff = premium_invoice_inputs
    tariff.rmp_source.points.all().delete()
    if reference_from is not None:
        DynamicPricePoint.objects.create(
            source=tariff.rmp_source, valid_from=reference_from, valid_to=QUARTER_BOUNDARY,
            price_chf_per_kwh=Decimal("0.04210"),
        )

    with pytest.raises(QuarterlyRmpMissingError) as error:
        bill(path, participant)

    assert error.value.as_dict()["source_id"] == str(tariff.rmp_source_id)
    assert error.value.missing_at == SPEC_READINGS[0].ts
    assert not participant.invoices.exists()


@pytest.mark.parametrize("path", BILLING_PATHS)
def test_unconfirmed_settlement_blocks_existing_premium_tariff(premium_invoice_inputs, path):
    participant, tariff = premium_invoice_inputs
    Tariff.objects.filter(pk=tariff.pk).update(feed_in_settlement_confirmed=False)

    with pytest.raises(DynamicTariffError) as error:
        bill(path, participant)

    assert error.value.as_dict()["code"] == "premium_settlement_required"
    assert not participant.invoices.exists()


@pytest.mark.parametrize("path", BILLING_PATHS)
def test_market_price_must_cover_the_whole_reading(premium_invoice_inputs, path):
    participant, tariff = premium_invoice_inputs
    timestamp = SPEC_READINGS[0].ts
    tariff.dynamic_source.points.filter(valid_from=timestamp).update(valid_to=timestamp + timedelta(minutes=5))

    with pytest.raises(DynamicPriceGapError) as error:
        bill(path, participant)

    assert error.value.missing_at == timestamp
    assert not participant.invoices.exists()


def unheld_hourly_reading(zev, meter_type, direction):
    meter = factories.MeteringPointFactory(zev=zev, meter_type=meter_type)
    MeterReading.objects.create(
        metering_point=meter, timestamp=SPEC_READINGS[0].ts, energy_kwh=Decimal("0.1000"),
        direction=direction, resolution=ReadingResolution.HOURLY,
    )


@pytest.mark.parametrize("path", BILLING_PATHS)
@pytest.mark.parametrize("held", [pytest.param(True, id="own-meter"), pytest.param(False, id="unassigned-meter")])
def test_coarse_reading_in_the_community_totals_blocks_premium_billing(premium_invoice_inputs, path, held):
    participant, _ = premium_invoice_inputs
    if held:
        MeterReading.objects.filter(timestamp=SPEC_READINGS[0].ts).update(resolution=ReadingResolution.HOURLY)
    else:
        # ADR 0013: an unassigned meter still feeds the community totals.
        unheld_hourly_reading(participant.zev, MeteringPointType.PRODUCTION, ReadingDirection.OUT)

    with pytest.raises(DynamicTariffError, match="15-minute readings") as error:
        bill(path, participant)

    assert error.value.as_dict()["code"] == "premium_reading_resolution"
    assert not participant.invoices.exists()


@pytest.mark.parametrize("path", ["generate", "generate-all"])
@pytest.mark.parametrize("code", [
    "premium_reading_resolution", "premium_settlement_required", "quarterly_rmp_missing", "dynamic_price_gap",
])
def test_premium_api_distinguishes_readings_and_each_missing_series(premium_invoice_inputs, admin_client, path, code):
    participant, tariff = premium_invoice_inputs
    if code == "premium_reading_resolution":
        unheld_hourly_reading(participant.zev, MeteringPointType.PRODUCTION, ReadingDirection.OUT)
    elif code == "premium_settlement_required":
        Tariff.objects.filter(pk=tariff.pk).update(feed_in_settlement_confirmed=False)
    elif code == "quarterly_rmp_missing":
        tariff.rmp_source.points.all().delete()
    else:
        tariff.dynamic_source.points.all().delete()

    payload = {"period_start": PERIOD[0].isoformat(), "period_end": PERIOD[1].isoformat()}
    if path == "generate":
        payload["participant_id"] = str(participant.pk)
    else:
        payload["zev_id"] = str(participant.zev_id)
    response = admin_client.post(f"/api/v1/invoices/invoices/{path}/", payload, format="json")

    assert response.status_code == 409, response.data
    assert response.data["code"] == code
    assert response.data["tariff_name"] == tariff.name
    source_id = tariff.rmp_source_id if code == "quarterly_rmp_missing" else tariff.dynamic_source_id
    assert response.data["source_id"] == str(source_id)
    if code in {"quarterly_rmp_missing", "dynamic_price_gap"}:
        assert datetime.fromisoformat(response.data["missing_at"]) == SPEC_READINGS[0].ts
    assert not participant.invoices.exists()


@pytest.mark.parametrize("path", BILLING_PATHS)
def test_unknown_resolution_is_an_allocation_error_even_with_a_premium(premium_invoice_inputs, path):
    participant, _ = premium_invoice_inputs
    MeterReading.objects.filter(timestamp=SPEC_READINGS[0].ts).update(resolution="QH")
    with pytest.raises(AllocationError, match="Unsupported reading resolutions"):
        bill(path, participant)


def test_coarse_reading_outside_the_community_totals_does_not_block(premium_invoice_inputs):
    participant, _ = premium_invoice_inputs
    # The totals read only imports from consumption meters, so this export is unused.
    unheld_hourly_reading(participant.zev, MeteringPointType.CONSUMPTION, ReadingDirection.OUT)

    invoice = generate_invoice(participant, *PERIOD)

    assert invoice.items.get().total_chf == Decimal("-0.19")


@pytest.mark.parametrize("path", BILLING_PATHS)
def test_coarse_reading_outside_premium_window_raises_mixed_resolution_error(premium_invoice_inputs, path):
    participant, tariff = premium_invoice_inputs
    tariff.valid_to = PERIOD[0]
    tariff.save(update_fields=["valid_to"])
    MeterReading.objects.filter(timestamp=SPEC_READINGS[-1].ts).update(resolution=ReadingResolution.HOURLY)

    with pytest.raises(AllocationError, match=r"Mixed reading resolutions.*15min, hourly"):
        bill(path, participant)


def test_premium_rechecks_new_hourly_import_when_reusing_a_batch_context(premium_invoice_inputs):
    participant, _tariff = premium_invoice_inputs
    zev = participant.zev
    context = InvoiceGenerationContext.build(zev, *PERIOD)
    generate_invoice(participant, *PERIOD, generation_context=context)
    meter = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.PRODUCTION)
    content = f"meter_id,date,00:00\n{meter.meter_id},{PERIOD[0]},1\n".encode()
    log = confirmed_import(
        SimpleUploadedFile("hourly.csv", content), factories.AdminFactory(), zev=zev,
        format_profile="daily_15min", interval_minutes=60, values_count=1,
        column_map={"timestamp": "date", "energy_start": "00:00"},
    )
    assert log.rows_imported == 1

    with pytest.raises(DynamicTariffError, match="15-minute readings"):
        generate_invoice(participant, *PERIOD, generation_context=context)

    assert participant.invoices.count() == 1


@pytest.mark.parametrize(("minimum", "rate", "total"), [
    pytest.param(Decimal("0.06000"), Decimal("0.06000"), Decimal("-1.11"), id="floor"),
    # Spot alone sums to 0.007242 over the seven readings.
    pytest.param(None, Decimal("-0.03875"), Decimal("-0.01"), id="spot-only"),
])
def test_floor_and_spot_only_tariffs_bill_without_a_reference(premium_invoice_inputs, minimum, rate, total):
    participant, tariff = premium_invoice_inputs
    tariff.rmp_source.points.all().delete()
    tariff.feed_in_pricing_mode = FeedInPricingMode.FLOOR
    tariff.rmp_source = None
    tariff.minimum_price_chf_per_kwh = minimum
    tariff.save()

    resolver = TariffResolver([tariff], InvoiceGenerationContext.build(participant.zev, *PERIOD))
    assert resolver.price_at(tariff, SPEC_READINGS[2].ts, reading_resolution=ReadingResolution.FIFTEEN_MIN) == (rate, None)

    preflight_invoice_generation(participant.zev, *PERIOD)
    invoice = generate_invoice(participant, *PERIOD)
    assert invoice.items.get().total_chf == total
    assert invoice.dynamic_evidence.get().source_id == tariff.dynamic_source_id


def test_negative_feed_in_charge_has_no_input_vat(premium_invoice_inputs):
    participant, tariff = premium_invoice_inputs
    clear_vat_rates()
    VatRate.objects.create(rate=Decimal("0.0810"), valid_from=date(2027, 1, 1))
    participant.zev.vat_mode = VatMode.INCLUSIVE
    participant.zev.save(update_fields=["vat_mode"])
    tariff.category = TariffCategory.LEVIES
    tariff.save(update_fields=["category"])
    # VAT would round this charge up to CHF 0.08.
    meter_id = participant.metering_point_assignments.get().metering_point_id
    MeterReading.objects.filter(metering_point_id=meter_id).exclude(timestamp=SPEC_READINGS[2].ts).delete()

    invoice = generate_invoice(participant, *PERIOD)

    item = invoice.items.get()
    assert item.unit_price_chf == Decimal("0.02085")
    assert item.total_chf == Decimal("0.07")
    assert invoice.embedded_vat_chf == Decimal("0.00")


def test_billed_quarterly_reference_cannot_be_revised(premium_invoice_inputs):
    participant, tariff = premium_invoice_inputs
    invoice = generate_invoice(participant, *PERIOD)
    q1 = tariff.rmp_source.points.get(valid_to=QUARTER_BOUNDARY)

    with pytest.raises(BilledPriceChanged):
        store_points(tariff.rmp_source, [PricePoint(q1.valid_from, q1.valid_to, Decimal("0.05000"))])

    q1.refresh_from_db()
    assert q1.price_chf_per_kwh == Decimal("0.04210")
    assert invoice.dynamic_evidence.count() == 2


def test_local_sale_value_uses_the_premium_rate(premium_invoice_inputs):
    participant, _ = premium_invoice_inputs
    factories.flat_tariff(participant.zev, energy_type=EnergyType.LOCAL, price="0.20000")
    consumer = factories.ParticipantFactory(zev=participant.zev, valid_from=date(2027, 1, 1))
    meter = factories.MeteringPointFactory(zev=participant.zev)
    factories.MeteringPointAssignmentFactory(
        metering_point=meter, participant=consumer, valid_from=date(2027, 1, 1),
    )
    MeterReading.objects.create(
        metering_point=meter, timestamp=SPEC_READINGS[0].ts, energy_kwh=Decimal("3.2500"),
        direction=ReadingDirection.IN,
    )

    invoice = generate_invoice(participant, *PERIOD)

    # Reading 1 is sold locally: 3.25 kWh at spot + premium (0.04140) = 0.13455,
    # not the 0.06 floor (0.20) or spot alone (0.08).
    assert invoice.total_local_sold_kwh == Decimal("3.2500")
    assert invoice.local_sale_feed_in_chf == Decimal("0.13")


def generation_errors(client, participant, period):
    """Exercise both the invoice and pre-queue error contracts."""
    for action, target in [
        ("generate", {"participant_id": str(participant.pk)}),
        ("generate-all", {"zev_id": str(participant.zev_id)}),
    ]:
        response = client.post(f"/api/v1/invoices/invoices/{action}/", {
            **target, "period_start": period[0].isoformat(), "period_end": period[1].isoformat(),
        }, format="json")
        assert response.status_code == 409, response.data
        yield response.json()
    assert not participant.invoices.exists()


@pytest.mark.parametrize("percentage", ["0", "50"])
def test_preexisting_percentage_overlap_blocks_only_the_affected_period(premium_invoice_inputs, admin_client, percentage):
    participant, premium = premium_invoice_inputs
    factories.flat_tariff(participant.zev, energy_type=EnergyType.GRID)
    other = factories.percentage_tariff(participant.zev, valid_from=PERIOD[1], percentage=percentage)
    # This combination could be saved before percentage exports were billed.
    Tariff.objects.filter(pk=other.pk).update(energy_type=EnergyType.FEED_IN)

    for error in generation_errors(admin_client, participant, PERIOD):
        assert error["code"] == "premium_base_overlap"
        assert error["tariff_name"] == premium.name
        assert error["other_name"] == other.name
        assert error["overlap_from"] == PERIOD[1].isoformat()

    preflight_invoice_generation(participant.zev, PERIOD[0], PERIOD[0])
    assert generate_invoice(participant, PERIOD[0], PERIOD[0]).items.count() == 1


def test_add_on_feed_in_tariff_credits_beside_the_premium(premium_invoice_inputs):
    participant, _ = premium_invoice_inputs
    hkn = Tariff.objects.create(
        zev=participant.zev, name="HKN", category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
        energy_type=EnergyType.FEED_IN, valid_from=date(2027, 1, 1), feed_in_role=FeedInRole.ADD_ON,
    )
    TariffPeriod.objects.create(tariff=hkn, period_type=PeriodType.FLAT, price_chf_per_kwh=Decimal("0.01000"))

    invoice = generate_invoice(participant, *PERIOD)

    # The premium line is unchanged; HKN adds 18.11 kWh x 0.01 = 0.1811 on the same kWh.
    assert sorted(invoice.items.values_list("total_chf", flat=True)) == [Decimal("-0.19"), Decimal("-0.18")]


@pytest.mark.parametrize("mode", [BillingMode.FIXED_SHARE, BillingMode.SUPPLY_DEMAND])
def test_all_local_fixed_share_waits_for_both_publications_across_quarters(premium_invoice_inputs, mode):
    producer, premium = premium_invoice_inputs
    buyer = factories.ParticipantFactory(zev=producer.zev)
    meter = factories.MeteringPointFactory(zev=buyer.zev)
    factories.MeteringPointAssignmentFactory(metering_point=meter, participant=buyer)
    for reading in SPEC_READINGS:
        MeterReading.objects.create(
            metering_point=meter, timestamp=reading.ts, direction=ReadingDirection.IN, energy_kwh=Decimal(reading.kwh),
        )
    factories.flat_tariff(buyer.zev, energy_type=EnergyType.GRID, price=".276")
    addon = factories.TariffFactory(zev=buyer.zev, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON)
    factories.TariffPeriodFactory(tariff=addon, price_chf_per_kwh=Decimal(".02"))
    factories.TariffFactory(
        zev=buyer.zev, billing_mode=mode, include_feed_in_add_ons=True,
        producer_share_percent=Decimal("50") if mode == BillingMode.FIXED_SHARE else None,
    )
    if mode == BillingMode.SUPPLY_DEMAND:
        start, end = period_window(*PERIOD)
        production = MeteringPoint.objects.get(zev=buyer.zev, meter_type=MeteringPointType.PRODUCTION)
        active = {reading.ts for reading in SPEC_READINGS}
        quarter = timedelta(minutes=15)
        MeterReading.objects.bulk_create([
            MeterReading(metering_point=point, timestamp=start + i * quarter, direction=direction, energy_kwh=0)
            for point, direction in ((meter, "in"), (production, "out"))
            for i in range((end - start) // quarter) if start + i * quarter not in active
        ])
    preflight_invoice_generation(buyer.zev, *PERIOD)
    invoice = generate_invoice(buyer, *PERIOD)
    expected = sum(Decimal(r.kwh) * (Decimal(".276") + Decimal(r.rate) + Decimal(".02")) / 2 for r in SPEC_READINGS)
    assert invoice.items.get().total_chf == expected.quantize(Decimal(".01"))
    assert set(invoice.dynamic_evidence.values_list("source_id", flat=True)) == {
        premium.dynamic_source_id, premium.rmp_source_id,
    }

    def local_prices():
        return [price for _, _, price in price_slots(
            buyer.zev, "local", "excl", QUARTER_BOUNDARY - timedelta(minutes=15),
            QUARTER_BOUNDARY + timedelta(minutes=15),
        )]

    expected_feed = [Decimal(".20255"), Decimal(".19235")] if mode == BillingMode.FIXED_SHARE else [None, None]
    assert local_prices() == expected_feed
    DynamicPricePoint.objects.filter(source=premium.rmp_source, valid_from=QUARTER_BOUNDARY).delete()
    assert local_prices() == [expected_feed[0], None]
    for path in BILLING_PATHS:
        with pytest.raises(QuarterlyRmpMissingError) as exc:
            bill(path, buyer)
        assert exc.value.missing_at == QUARTER_BOUNDARY
    assert buyer.invoices.get().pk == invoice.pk
