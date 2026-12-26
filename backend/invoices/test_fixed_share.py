"""Synthetic interval trades, independent of provider data."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from accounts.models import VatRate
from allocation.validity import period_window
from feasibility.prefill import _internal_energy_price
from invoices.contract_pdf import _build_local_tariff_display
from invoices.contract_translations import CONTRACT_TRANSLATIONS
from invoices.engine import (
    DynamicPriceGapError, DynamicReadingPriceChangeError, FixedShareInputError, InvoiceGenerationContext, TariffResolver,
    generate_invoice, preflight_invoice_generation,
)
from invoices.models import InvoiceStatus
from invoices.readiness import compute_readiness, compute_readiness_many
from invoices.replay import consumption_replay
from invoices.tariff_progression import build_progression
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from tariffs.models import BillingMode, EnergyType, FeedInRole, PeriodType, Tariff, TariffCategory
from tariffs.price_feed.prices import price_slots
from tariffs.pricing import fixed_share_price
from testing import factories
from testing.helpers import clear_vat_rates
from zev.models import AllocationMode, MeteringPointType, VatMode

from .test_dynamic_pricing import dynamic_tariff, generation_errors, make_source, store

pytestmark = pytest.mark.django_db
JAN = date(2026, 1, 1)
END = date(2026, 1, 31)
TS = datetime(2026, 1, 5, 11, tzinfo=timezone.utc)
WEEK = timedelta(days=7)


def fixed(zev, share="50", **kw):
    return factories.TariffFactory(
        zev=zev, billing_mode=BillingMode.FIXED_SHARE, producer_share_percent=Decimal(share), **kw,
    )


def inputs(zev):
    grid = factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.276")
    feed = factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price="0.08")
    return grid, feed


def meter(person, production, quantities, mode=AllocationMode.PERSONAL):
    point = factories.MeteringPointFactory(
        zev=person.zev, meter_type=MeteringPointType.PRODUCTION if production else MeteringPointType.CONSUMPTION,
    )
    factories.MeteringPointAssignmentFactory(metering_point=point, participant=person, allocation_mode=mode)
    for ts, quantity in quantities:
        MeterReading.objects.create(
            metering_point=point, timestamp=ts, energy_kwh=Decimal(quantity),
            direction=ReadingDirection.OUT if production else ReadingDirection.IN,
        )
    return point


def trade(zev, quantities=((TS, "100"),), mode=AllocationMode.PERSONAL):
    buyer, seller = factories.ParticipantFactory.create_batch(2, zev=zev)
    meter(buyer, False, quantities, mode)
    meter(seller, True, quantities, mode)
    return buyer, seller


def slot(zev, ts=TS, vat="incl"):
    return next(price_slots(zev, "local", vat, ts, ts + timedelta(minutes=15)))[2]


@pytest.mark.parametrize("grid,feed,share,floor,expected", [
    (".276", ".080", "50", False, ".178"), (".276", ".080", "25", False, ".129"),
    (".276", ".080", "0", False, ".080"), (".276", ".080", "100", False, ".276"),
    (".080", ".276", "25", False, ".227"), (".02", "-.08", "25", False, "-.055"),
    ("-.03", "-.08", "25", True, "0"), (".27601", ".08002", "12.34", False, ".104205166"),
])
def test_signed_interpolation(grid, feed, share, floor, expected):
    tariff = Tariff(producer_share_percent=Decimal(share), local_zero_floor=floor)
    assert fixed_share_price(tariff, Decimal(grid), Decimal(feed)) == Decimal(expected)


@pytest.mark.parametrize("grid,feed,floor,cap,expected", [
    (".20", ".30", False, "100", ".20"), (".20", ".30", False, "80", ".16"),
    (".276", ".080", False, "80", ".178"),
    # 80% of a negative grid price would be above the grid price, and the cap overrides the floor.
    ("-.10", ".05", False, "80", "-.10"), ("-.10", ".05", True, "80", "-.10"), ("-.10", "-.30", False, "80", "-.20"),
])
def test_cap_comes_last_and_never_exceeds_the_grid_price(grid, feed, floor, cap, expected):
    tariff = Tariff(
        producer_share_percent=Decimal("50"), local_zero_floor=floor, grid_price_cap_percent=Decimal(cap),
    )
    assert fixed_share_price(tariff, Decimal(grid), Decimal(feed)) == Decimal(expected)


def test_buyers_and_producers_share_the_capped_price(zev):
    clear_vat_rates()
    VatRate.objects.create(valid_from=JAN, rate=Decimal(".081"))
    zev.vat_mode = VatMode.INCLUSIVE
    zev.save()
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".20")
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=".30")
    fixed(zev, grid_price_cap_percent=Decimal("80"))
    charged, credited = [generate_invoice(p, JAN, END) for p in trade(zev)]
    # The cap uses the same grid price as the formula, including input VAT.
    assert [i.items.get(item_type="local_energy").unit_price_chf for i in (charged, credited)] == [
        Decimal(".17296"), Decimal("-.17296"),
    ]
    assert "80.00%" in charged.items.get(item_type="local_energy").description
    assert slot(zev) == Decimal(".17296")


@pytest.mark.parametrize("mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
def test_shared_kwh_use_same_price_and_preserve_opportunity_cost(zev, mode):
    inputs(zev)
    local = fixed(zev)
    extra = factories.TariffFactory(zev=zev, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON)
    factories.TariffPeriodFactory(tariff=extra, price_chf_per_kwh=Decimal(".01"))
    buyer, seller = trade(zev, mode=mode)
    preflight_invoice_generation(zev, JAN, END)
    preview = generate_invoice(buyer, JAN, END, preview=True)
    assert not buyer.invoices.exists()
    charged, credited = [generate_invoice(p, JAN, END) for p in (buyer, seller)]
    assert charged.total_chf == preview.total_chf
    lines = [line for invoice in (charged, credited) for line in invoice.items.all()]
    assert all(line.item_type == "local_energy" and "50.00%" in line.description for line in lines)
    assert {line.unit_price_chf for line in lines} == {Decimal(".178"), Decimal("-.178")}
    assert sum(line.total_chf for line in lines if line.total_chf > 0) == Decimal("17.80")
    assert sum(line.total_chf for line in lines) == 0
    assert charged.local_sale_feed_in_chf + credited.local_sale_feed_in_chf == Decimal("9")
    assert slot(zev) == Decimal(".178")
    local.producer_share_percent = Decimal("0")
    local.save()
    assert priced_item(charged).unit_price_chf == Decimal(".178")


def priced_item(invoice):
    return invoice.items.get(item_type="local_energy", unit_price_chf__gte=0)


@pytest.mark.parametrize("mode,expected", [
    (VatMode.INCLUSIVE, ".18918"), (VatMode.NOT_REGISTERED, ".178"), (VatMode.REGISTERED, ".178"),
])
def test_period_end_vat_and_direct_grid_components(zev, mode, expected):
    clear_vat_rates()
    VatRate.objects.create(valid_from=END, rate=Decimal(".081"))
    zev.vat_mode = mode
    zev.vat_number = "CHE-123.456.789 MWST" if mode == VatMode.REGISTERED else ""
    zev.save()
    fixed(zev)
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".2")
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".076", category=TariffCategory.LEVIES)
    factories.percentage_tariff(zev, energy_type=EnergyType.GRID, percentage="80")
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=".08")
    buyer, seller = trade(zev)
    assert priced_item(generate_invoice(buyer, JAN, END)).unit_price_chf == Decimal(expected)
    credit = generate_invoice(seller, JAN, END)
    assert credit.items.get().unit_price_chf == -Decimal(expected)
    assert credit.vat_chf == 0
    assert slot(zev, vat="excl") == Decimal(".178")
    chart = build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", date_from=END, date_to=END)
    result = chart["intervals"][0]["slots"][0]
    assert result["net"] == "0.17800"
    if mode == VatMode.INCLUSIVE:
        assert result["gross"] == "0.18918"


@pytest.mark.parametrize("percentage,expected", [("0", ".138"), ("50", ".207")])
def test_percentage_feed_in_is_resolved_even_at_zero(zev, percentage, expected):
    fixed(zev, include_feed_in_add_ons=True)
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".276")
    factories.percentage_tariff(zev, energy_type=EnergyType.FEED_IN, percentage=percentage)
    # Same weekday and wall time. Only the set of active supplements changes.
    addon = factories.TariffFactory(
        zev=zev, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON, valid_from=(TS + WEEK).date(),
    )
    factories.TariffPeriodFactory(tariff=addon, price_chf_per_kwh=Decimal(".02"))
    buyer, _ = trade(zev, [(TS, "10"), (TS + WEEK, "10")])
    assert slot(zev) == Decimal(expected)
    assert slot(zev, TS + WEEK) == Decimal(expected) + Decimal(".01")
    assert priced_item(generate_invoice(buyer, JAN, END)).unit_price_chf == Decimal(expected) + Decimal(".005")


def test_fixed_share_requires_both_inputs_only_on_local_volume(zev, admin_client):
    fixed(zev, "100")
    buyer = factories.ParticipantFactory(zev=zev)
    meter(buyer, False, [(TS, "10")])
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0")
    preflight_invoice_generation(zev, JAN, END)
    assert generate_invoice(buyer, JAN, END, preview=True).total_local_kwh == 0
    meter(factories.ParticipantFactory(zev=zev), True, [(TS, "10")])
    addon = factories.TariffFactory(zev=zev, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON)
    factories.TariffPeriodFactory(tariff=addon)
    for error in generation_errors(admin_client, buyer, (JAN, END)):
        assert error["code"] == "fixed_share_feed_in_missing"
    assert slot(zev) is None
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price="0")
    assert slot(zev) == 0
    grid_fee = factories.TariffFactory(zev=zev, energy_type=EnergyType.GRID, category=TariffCategory.GRID_FEES)
    with pytest.raises(FixedShareInputError, match="direct grid"):
        generate_invoice(buyer, JAN, END, preview=True)
    assert slot(zev) is None
    factories.TariffPeriodFactory(tariff=grid_fee, price_chf_per_kwh=0)
    assert priced_item(generate_invoice(buyer, JAN, END)).unit_price_chf == 0


def test_missing_base_blocks_correction_and_preserves_issued_invoice(zev, owner_client):
    _, feed = inputs(zev)
    fixed(zev)
    buyer, _ = trade(zev)
    invoice = generate_invoice(buyer, JAN, END)
    invoice.status = InvoiceStatus.APPROVED
    invoice.save(update_fields=["status"])
    feed.valid_to = TS.date() - timedelta(days=1)
    feed.save()
    for action in ("calculation-preview", "replace"):
        response = owner_client.post(f"/api/v1/invoices/invoices/{invoice.pk}/{action}/")
        assert response.status_code == 409, response.data
        assert response.data["code"] == "fixed_share_feed_in_missing"
        assert response.data["missing_at"] == TS.isoformat()
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.APPROVED
    assert buyer.invoices.get().pk == invoice.pk
    assert priced_item(invoice).unit_price_chf == Decimal(".178")


def test_legacy_overlap_is_blocked_even_with_a_zero_band(zev):
    zev.billing_interval = "monthly"
    zev.save()
    inputs(zev)
    other = factories.percentage_tariff(zev, energy_type=EnergyType.FEED_IN, percentage="0")
    with pytest.raises(ValidationError, match="one feed-in base"):
        fixed(zev)
    other.valid_from = date(2027, 1, 1)
    other.save()
    fixed(zev, valid_to=END)
    Tariff.objects.filter(pk=other.pk).update(valid_from=JAN)
    trade(zev)
    with pytest.raises(FixedShareInputError):
        preflight_invoice_generation(zev, JAN, END)
    assert slot(zev) is None
    for result in [compute_readiness(zev, JAN, END), compute_readiness_many(zev, [JAN])[0]]:
        step = next(s for s in result["steps"] if s["key"] == "tariffs")
        assert "fixed_share_feed_in_overlap" in step["detail_data"]["price_issues"]


@pytest.mark.parametrize("dynamic_type", [EnergyType.GRID, EnergyType.FEED_IN])
def test_indirect_dynamic_prices_are_instant_specific_and_weighted(zev, dynamic_type):
    source = make_source(tariff_type=dynamic_type)
    dynamic_tariff(zev, source, energy_type=dynamic_type)
    other = EnergyType.GRID if dynamic_type == EnergyType.FEED_IN else EnergyType.FEED_IN
    factories.flat_tariff(zev, energy_type=other, price=".1")
    fixed(zev)
    buyer, _ = trade(zev, [(TS, "10"), (TS + WEEK, "30")])
    store(source, TS, ".2")
    with pytest.raises(DynamicPriceGapError):
        preflight_invoice_generation(zev, JAN, END)
    with pytest.raises(DynamicPriceGapError):
        generate_invoice(buyer, JAN, END)
    assert slot(zev) == Decimal(".15")
    assert slot(zev, TS + WEEK) is None
    store(source, TS + WEEK, ".4")
    preflight_invoice_generation(zev, JAN, END)
    replay = consumption_replay(buyer, JAN, END)[JAN].price()
    assert replay.lines[0].unit_price == Decimal(".225")
    assert not buyer.invoices.exists()
    invoice = generate_invoice(buyer, JAN, END)
    assert priced_item(invoice).unit_price_chf == Decimal(".225")
    assert invoice.dynamic_evidence.get().source_id == source.pk
    assert _internal_energy_price(zev, TS.date()) is None


def test_feed_in_floor_and_resolution_are_respected_when_nothing_is_exported(zev):
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN, minimum_price_chf_per_kwh=Decimal(".08"))
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".276")
    local = fixed(zev)
    buyer, _ = trade(zev)
    store(source, TS, "-.2")
    store(source, TS + timedelta(minutes=15), ".12", minutes=45)
    resolver = TariffResolver(list(zev.tariffs.prefetch_related("periods")), InvoiceGenerationContext.build(zev, JAN, END))
    assert resolver.price_at(local, TS, reading_resolution=ReadingResolution.FIFTEEN_MIN) == (Decimal(".178"), None)
    assert slot(zev) == Decimal(".178")
    resolver.rates("local", TS, TS.date(), reading_resolution=ReadingResolution.FIFTEEN_MIN)
    with pytest.raises(DynamicReadingPriceChangeError):
        resolver.rates("local", TS, TS.date(), reading_resolution=ReadingResolution.HOURLY)
    MeterReading.objects.filter(timestamp=TS).update(resolution=ReadingResolution.HOURLY)
    with pytest.raises(DynamicReadingPriceChangeError):
        preflight_invoice_generation(zev, JAN, END)
    with pytest.raises(DynamicReadingPriceChangeError):
        generate_invoice(buyer, JAN, END, preview=True)


@pytest.mark.parametrize("include,amount", [(False, "17.80"), (True, "18.80")])
def test_hkn_option_changes_only_the_local_reference(zev, include, amount):
    zev.invoice_language = "en"
    zev.save()
    inputs(zev)
    fixed(zev, include_feed_in_add_ons=include)
    addon = factories.TariffFactory(zev=zev, name="HKN", energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON)
    factories.TariffPeriodFactory(tariff=addon, price_chf_per_kwh=Decimal(".02"))
    buyer, seller = factories.ParticipantFactory.create_batch(2, zev=zev)
    meter(buyer, False, [(TS, "100")])
    meter(seller, True, [(TS, "120")])
    invoice = generate_invoice(seller, JAN, END)
    sale = invoice.items.get(item_type="local_energy")
    assert sale.total_chf == -Decimal(amount)
    assert ("feed-in includes add-ons" in sale.description) == include
    assert generate_invoice(buyer, JAN, END).items.get().total_chf == Decimal(amount)
    assert sorted(invoice.items.filter(item_type="feed_in").values_list("total_chf", flat=True)) == [
        Decimal("-1.60"), Decimal("-.40"),
    ]
    assert invoice.local_sale_feed_in_chf == Decimal("10")
    assert slot(zev) == _internal_energy_price(zev, TS.date()) == Decimal(amount) / 100


def test_add_ons_follow_the_feed_in_minimum_and_only_apply_on_their_own_dates(zev):
    zev.invoice_language = "en"
    zev.save()
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN, minimum_price_chf_per_kwh=Decimal(".06"))
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".276")
    fixed(zev, include_feed_in_add_ons=True)
    start, _ = period_window(TS.date(), TS.date())
    store(source, start, ".04", minutes=1440)
    for name, price in [("HKN", ".015"), ("Bonus", ".005")]:
        addon = factories.TariffFactory(
            zev=zev, name=name, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON, valid_to=TS.date(),
        )
        factories.TariffPeriodFactory(tariff=addon, price_chf_per_kwh=Decimal(price))
    buyer, _ = trade(zev)
    assert slot(zev) == priced_item(generate_invoice(buyer, JAN, END)).unit_price_chf == Decimal(".178")
    row = _build_local_tariff_display(zev, CONTRACT_TRANSLATIONS["en"], "dd.MM.yyyy", TS.date())[0]
    assert "feed-in includes add-ons" in row["rate_description"] and row["rate_rp"] == "17.800"
    chart = build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", date_from=TS.date(), date_to=TS.date())
    assert chart["intervals"][0]["slots"][0]["net"] == "0.17800"
    store(source, TS + WEEK, ".04")
    assert slot(zev, TS + WEEK) == Decimal(".168")


def test_selected_add_on_needs_a_price_but_zero_is_valid(zev, admin_client):
    zev.billing_interval = "monthly"
    zev.save()
    inputs(zev)
    fixed(zev, include_feed_in_add_ons=True)
    addon = factories.TariffFactory(zev=zev, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON)
    buyer, _ = trade(zev)
    for error in generation_errors(admin_client, buyer, (JAN, END)):
        assert error["code"] == "fixed_share_add_on_missing"
    assert slot(zev) is None
    for result in [compute_readiness(zev, JAN, END), compute_readiness_many(zev, [JAN])[0]]:
        step = next(s for s in result["steps"] if s["key"] == "tariffs")
        assert "fixed_share_add_on_missing" in step["detail_data"]["price_issues"]
    factories.TariffPeriodFactory(tariff=addon, price_chf_per_kwh=Decimal("0"))
    assert slot(zev) == Decimal(".178")


def test_dynamic_add_on_is_required_only_when_selected_and_is_frozen(zev):
    inputs(zev)
    local = fixed(zev)
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN, feed_in_role=FeedInRole.ADD_ON)
    buyer, _ = trade(zev, [(TS, "10"), (TS + WEEK, "30")])
    store(source, TS, ".02")
    preflight_invoice_generation(zev, JAN, END)
    assert slot(zev, TS + WEEK) == Decimal(".178")
    local.include_feed_in_add_ons = True
    local.save()
    with pytest.raises(DynamicPriceGapError):
        preflight_invoice_generation(zev, JAN, END)
    assert slot(zev, TS + WEEK) is None
    store(source, TS + WEEK, ".04")
    assert consumption_replay(buyer, JAN, END)[JAN].price().lines[0].unit_price == Decimal(".19550")
    invoice = generate_invoice(buyer, JAN, END)
    assert priced_item(invoice).unit_price_chf == Decimal(".19550")
    assert invoice.dynamic_evidence.get().source_id == source.pk


def test_autumn_hour_has_two_prices_and_negative_local_rates_reverse_the_transfer(zev):
    source = make_source(tariff_type=EnergyType.GRID)
    dynamic_tariff(zev, source)
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price="0")
    fixed(zev)
    first = datetime(2026, 10, 25, 0, 15, tzinfo=timezone.utc)
    second = first + timedelta(hours=1)
    store(source, first, "-.4")
    store(source, second, ".2")
    buyer, seller = trade(zev, [(first, "20"), (second, "10")])
    assert [slot(zev, ts) for ts in (first, second)] == [Decimal("-.2"), Decimal(".1")]
    invoices = [generate_invoice(p, first.date(), first.date()) for p in (buyer, seller)]
    assert [i.items.get().unit_price_chf for i in invoices] == [Decimal("-.1"), Decimal(".1")]
    assert [i.items.get().total_chf for i in invoices] == [Decimal("-3"), Decimal("3")]


def test_time_bands_and_successive_versions_at_same_wall_time(zev, django_assert_num_queries):
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".276")
    feed = factories.TariffFactory(zev=zev, energy_type=EnergyType.FEED_IN, valid_to=TS.date())
    factories.TariffPeriodFactory(tariff=feed, period_type=PeriodType.HIGH, time_from=time(12), time_to=time(13),
                                 price_chf_per_kwh=Decimal(".08"))
    factories.TariffPeriodFactory(tariff=feed, period_type=PeriodType.LOW, price_chf_per_kwh=Decimal(".04"))
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=".1", valid_from=TS.date() + timedelta(days=1))
    fixed(zev, valid_to=(TS + WEEK).date())
    fixed(zev, "25", valid_from=(TS + WEEK).date() + timedelta(days=1))
    resolver = TariffResolver(list(zev.tariffs.prefetch_related("periods")), InvoiceGenerationContext.build(zev, JAN, END))
    with django_assert_num_queries(0):
        for ts, price in [(TS, ".178"), (TS + timedelta(hours=1), ".158"), (TS + WEEK, ".188"), (TS + 2 * WEEK, ".144")]:
            energy, _ = resolver.rates(EnergyType.LOCAL, ts, ts.date(), reading_resolution="15min")
            assert energy[0].price == Decimal(price)


def test_a_lone_timed_band_prices_other_hours_as_in_ordinary_billing(zev):
    band = {"period_type": PeriodType.HIGH, "time_from": time(8), "time_to": time(9)}
    grid = factories.TariffFactory(zev=zev, energy_type=EnergyType.GRID)
    factories.TariffPeriodFactory(tariff=grid, price_chf_per_kwh=Decimal(".276"), **band)
    feed = factories.percentage_tariff(zev, energy_type=EnergyType.FEED_IN, percentage="50")
    feed.periods.update(**band)
    fixed(zev)
    buyer, _ = trade(zev)
    preflight_invoice_generation(zev, JAN, END)
    assert slot(zev) == priced_item(generate_invoice(buyer, JAN, END)).unit_price_chf == Decimal(".207")
