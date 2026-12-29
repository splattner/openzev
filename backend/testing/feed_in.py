"""Shared synthetic feed-in sources and tariffs for API and lock tests."""
from datetime import date
from decimal import Decimal

from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, FeedInPricingMode, FeedInRole, Tariff, TariffCategory
from testing import factories


def make_source(**fields) -> DynamicTariffSource:
    return DynamicTariffSource.objects.create(**{"label": "Price source", **fields})


def reference_source(technology="pv", url=QUARTERLY_URL) -> DynamicTariffSource:
    return make_source(
        api_version=DynamicApiVersion.BFE_RMP, tariff_type=EnergyType.FEED_IN,
        url=url, tariff_name=technology,
    )


def make_premium_sources():
    market = DynamicTariffSource(
        label="Synthetic BFE day-ahead prices", url="https://example.invalid/bfe-market-prices",
        api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN, enabled=True,
    )
    # Only the BFE importer (Phase C) may create this source; tests bypass the gate.
    DynamicTariffSource.objects.bulk_create([market])
    return market, reference_source()


def seed_market_display(market, *periods):
    """Compressed, sometimes incomplete display fixtures bypass the quarter importer."""
    assert market.api_version == DynamicApiVersion.BFE_MARKET_PRICE
    DynamicPricePoint.objects.bulk_create([
        DynamicPricePoint(source=market, valid_from=start, valid_to=end, price_chf_per_kwh=Decimal(price))
        for (start, end), price in periods
    ])
    DynamicTariffSource.objects.filter(pk=market.pk).update(
        covers_from=min(bounds[0] for bounds, _ in periods), covers_to=max(bounds[1] for bounds, _ in periods),
    )


def feed_in_tariff(market, reference, *, premium=True, **fields) -> Tariff:
    pricing = (
        {"dynamic_source": market, "feed_in_pricing_mode": FeedInPricingMode.STATUTORY_PREMIUM,
         "rmp_source": reference, "feed_in_settlement_confirmed": True}
        if premium
        # A transitional plant (Art. 80c EnV): the quarterly reference with a floor.
        else {"dynamic_source": reference}
    )
    return Tariff.objects.create(**{
        "name": "Export", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.FEED_IN, "valid_from": date(2027, 1, 1),
        "minimum_price_chf_per_kwh": Decimal("0.06000"), **pricing, **fields,
        "zev": fields.get("zev") or factories.ZevFactory(),
    })


def static_feed_in(zev, name="HKN", *, valid_from=date(2027, 1, 1), role=FeedInRole.BASE, **fields) -> Tariff:
    """A fixed-price feed-in tariff; its price bands do not matter to these checks."""
    return Tariff.objects.create(
        zev=zev, name=name, category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
        energy_type=EnergyType.FEED_IN, valid_from=valid_from, feed_in_role=role, **fields,
    )
