"""Tariff displays need a representative price when there is no consumption timestamp."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal

import pytest

from tariffs.display_pricing import build_tariff_display_summaries, display_grid_base_summary
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource
from tariffs.dynamic.pricing import summarize_dynamic_tariff, summarize_requests
from tariffs.dynamic.storage import store_points
from tariffs.dynamic.vse_v1 import PricePoint
from tariffs.serializers import TariffSerializer
from tariffs.models import (
    BillingMode, EnergyType, FeedInPricingMode, PeriodType, Tariff, TariffCategory, TariffPeriod,
)
from testing import factories
from testing.feed_in import seed_market_display
from testing.openapi import openapi_snapshot, snapshot_validator

from .tariff_pricing import grid_base_is_multiband

pytestmark = pytest.mark.django_db

UTC = timezone.utc
ZURICH = ZoneInfo("Europe/Zurich")


def make_source(**overrides) -> DynamicTariffSource:
    defaults = {
        "label": "Groupe E vario — grid", "url": "https://api.tariffs.groupe-e.ch/v2/tariffs",
        "api_version": "v1_0_5", "tariff_type": "grid", "tariff_name": "vario",
    }
    return DynamicTariffSource.objects.create(**{**defaults, **overrides})


def dynamic_tariff(zev, source, **overrides) -> Tariff:
    defaults = {
        "zev": zev, "name": "Grid (dynamic)", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.GRID,
        "valid_from": date(2026, 1, 1), "dynamic_source": source,
    }
    return Tariff.objects.create(**{**defaults, **overrides})


def static_tariff(zev, **overrides) -> Tariff:
    # A ``percentage`` kwarg is not a Tariff field any more (it lives on a
    # band); pulled out here so every existing call site can keep asking for
    # one and get a single flat band with it, same as before bands existed.
    percentage = overrides.pop("percentage", None)
    defaults = {
        "zev": zev, "name": "Grid", "category": TariffCategory.ENERGY,
        "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.GRID,
        "valid_from": date(2026, 1, 1),
    }
    tariff = Tariff.objects.create(**{**defaults, **overrides})
    if percentage is not None:
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.FLAT, percentage=Decimal(str(percentage)),
        )
    return tariff


def store(source, valid_from: datetime, price: str, *, minutes=15):
    DynamicPricePoint.objects.create(
        source=source, valid_from=valid_from, valid_to=valid_from + timedelta(minutes=minutes),
        price_chf_per_kwh=Decimal(price),
    )


class TestDynamicAverageChfPerKwh:
    def test_none_when_nothing_has_been_fetched(self):
        zev = factories.ZevFactory()
        tariff = dynamic_tariff(zev, make_source())

        assert summarize_dynamic_tariff(tariff, as_of=date(2026, 1, 1)).average_chf_per_kwh is None

    def test_the_average_is_weighted_by_interval_duration(self):
        zev = factories.ZevFactory()
        source = make_source()
        tariff = dynamic_tariff(zev, source)
        store(source, datetime(2026, 1, 1, 10, tzinfo=UTC), "0.10000", minutes=15)
        store(source, datetime(2026, 1, 1, 11, tzinfo=UTC), "0.30000", minutes=45)

        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 1, 1)
        ).average_chf_per_kwh == Decimal("0.25000")

    def test_negative_points_pull_the_average_down(self):
        zev = factories.ZevFactory()
        source = make_source()
        tariff = dynamic_tariff(zev, source)
        store(source, datetime(2026, 1, 1, 10, tzinfo=UTC), "0.10000")
        store(source, datetime(2026, 1, 1, 11, tzinfo=UTC), "-0.10000")

        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 1, 1)
        ).average_chf_per_kwh == Decimal("0.00000")

    def test_points_older_than_the_display_window_do_not_affect_the_average(self):
        zev = factories.ZevFactory()
        source = make_source()
        tariff = dynamic_tariff(zev, source)
        store(source, datetime(2026, 1, 1, 10, tzinfo=UTC), "9.00000")
        store(source, datetime(2026, 2, 1, 10, tzinfo=UTC), "0.20000")

        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 2, 1)
        ).average_chf_per_kwh == Decimal("0.20000")

    def test_summary_distinguishes_complete_partial_and_unavailable(self):
        zev = factories.ZevFactory()
        source = make_source()
        tariff = dynamic_tariff(zev, source)
        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 1, 1), days=1
        ).status == "unavailable"

        # The window is the Swiss civil day (ADR 0026).
        store(source, datetime(2026, 1, 1, 0, tzinfo=ZURICH), "0.20000", minutes=60)
        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 1, 1), days=1
        ).status == "partial"

        source.points.all().delete()
        store(source, datetime(2026, 1, 1, 0, tzinfo=ZURICH), "0.20000", minutes=24 * 60)
        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 1, 1), days=1
        ).status == "complete"

    def test_a_period_published_source_anchors_on_the_end_of_coverage(self):
        # BFE publishes a quarter on the 10th working day *after* it ends, so
        # a window anchored on today permanently sits in the unpublished
        # stretch: the tariff would read "price unavailable" roughly ten weeks
        # out of every thirteen, printed document included.
        from tariffs.dynamic.storage import store_points
        from tariffs.dynamic.vse_v1 import PricePoint

        zev = factories.ZevFactory()
        source = make_source(
            label="BFE reference market price — PV",
            url="https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv",
            api_version="bfe_rmp", request_mode="exact_url", supports_range=False,
            tariff_type="feed_in", tariff_name="pv",
        )
        # Q2 2026 in Europe/Zurich civil time, stored as UTC.
        store_points(source, [PricePoint(
            datetime(2026, 3, 31, 22, tzinfo=UTC), datetime(2026, 6, 30, 22, tzinfo=UTC),
            Decimal("0.03896"),
        )])
        tariff = dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN)

        # Two and a half months after the last published quarter ended.
        summary = summarize_dynamic_tariff(tariff, as_of=date(2026, 9, 15))

        assert summary.status == "complete"
        assert summary.average_chf_per_kwh == Decimal("0.03896")
        # The quarter ends at Swiss midnight, so 30 June is covered whole.
        assert summary.reference_to == date(2026, 6, 30)

    def test_a_vse_source_still_reports_a_stalled_series_as_unavailable(self):
        # The same anchoring must not apply to a continuously published
        # endpoint: there, an empty recent window is how a stalled fetch
        # surfaces, and hiding it behind a month-old average would bury it.
        zev = factories.ZevFactory()
        source = make_source()
        tariff = dynamic_tariff(zev, source)
        store(source, datetime(2026, 1, 5, 10, tzinfo=UTC), "0.20000")

        assert summarize_dynamic_tariff(tariff, as_of=date(2026, 9, 15)).status == "unavailable"

    def test_a_minimum_price_floors_each_interval_before_weighting(self):
        # Flooring the finished average instead would produce a different
        # number here (0.25000, the raw average, since it already clears the
        # floor) than flooring per interval does — the discrepancy is exactly
        # what would let the contract/overview disagree with the invoice,
        # which prices per interval via TariffResolver.price_at.
        zev = factories.ZevFactory()
        source = make_source(tariff_type="feed_in", tariff_name="")
        tariff = dynamic_tariff(
            zev, source, energy_type=EnergyType.FEED_IN,
            minimum_price_chf_per_kwh=Decimal("0.08000"),
        )
        store(source, datetime(2026, 1, 1, 10, tzinfo=UTC), "0.05000", minutes=15)
        store(source, datetime(2026, 1, 1, 11, tzinfo=UTC), "0.30000", minutes=45)

        # Per-interval floor: (0.08*15 + 0.30*45) / 60 = 0.24500.
        assert summarize_dynamic_tariff(
            tariff, as_of=date(2026, 1, 1)
        ).average_chf_per_kwh == Decimal("0.24500")


class TestDisplayGridBaseWithDynamicTariffs:
    @pytest.mark.parametrize("types,expected", [
        (["band", "low", "high", "flat"], "0.4"),
        (["band", "low", "high"], "0.3"),
        (["band", "low"], "0.2"),
        (["band"], "0.1"),
    ])
    def test_static_fallback_is_flat_then_ht_then_nt_then_band(self, types, expected):
        tariff = static_tariff(factories.ZevFactory())
        for index, kind in enumerate(types, start=1):
            TariffPeriod.objects.create(tariff=tariff, period_type=kind, price_chf_per_kwh=Decimal(index) / 10)
        assert display_grid_base_summary([tariff], as_of=date(2026, 1, 1)).price_chf_per_kwh == Decimal(expected)

    @pytest.mark.parametrize(("kind", "price", "base_price", "status", "displayable"), [
        ("empty", None, "0", None, False),
        ("static", "0.00000", "0.00000", None, False),
        ("static", "-0.20000", "-0.20000", None, False),
        ("dynamic", "0.00000", "0.00000", "partial", True),
        ("dynamic", "-0.20000", "-0.20000", "partial", True),
        ("dynamic", None, None, "unavailable", False),
    ])
    def test_grid_base_amount_and_pdf_eligibility(self, kind, price, base_price, status, displayable):
        zev = factories.ZevFactory()
        grids = []
        if kind == "static":
            grid = static_tariff(zev)
            TariffPeriod.objects.create(tariff=grid, price_chf_per_kwh=Decimal(price))
            grids.append(grid)
        elif kind == "dynamic":
            source = make_source()
            grids.append(dynamic_tariff(zev, source))
            if price is not None:
                store(source, datetime(2026, 1, 1, tzinfo=UTC), price)

        base = display_grid_base_summary(grids, as_of=date(2026, 1, 1))
        assert base.as_dict() == {
            "price_chf_per_kwh": base_price, "dynamic_status": status, "reference_date": "2026-01-01",
        }
        assert base.has_effective_price is displayable

    @pytest.mark.parametrize("reverse", [False, True])
    def test_unavailable_wins_over_partial_in_either_order(self, reverse):
        zev = factories.ZevFactory()
        partial = dynamic_tariff(zev, make_source(), name="Partial")
        missing = dynamic_tariff(zev, make_source(tariff_name="missing"), name="Missing")
        store(partial.dynamic_source, datetime(2026, 1, 1, tzinfo=UTC), "0.1")
        components = [partial, missing] if reverse else [missing, partial]
        base = display_grid_base_summary(components, as_of=date(2026, 1, 1))
        assert base.price_chf_per_kwh is None
        assert base.dynamic_status == "unavailable"

    def test_bandless_grid_is_unavailable_until_a_price_is_set_even_if_zero(self):
        zev = factories.ZevFactory()
        grid = static_tariff(zev)
        local = static_tariff(zev, name="Local", energy_type="local", billing_mode="percentage_of_energy",
                              percentage=50)

        def base_price():
            tariffs = list(zev.tariffs.prefetch_related("periods"))
            summaries = build_tariff_display_summaries(tariffs, as_of=date(2026, 1, 1))
            return summaries.percentage_bases[local.pk].price_chf_per_kwh

        assert base_price() is None
        TariffPeriod.objects.create(tariff=grid, price_chf_per_kwh=Decimal("0"))
        assert base_price() == Decimal("0")

    def test_an_unpriced_representative_band_withholds_the_whole_grid_base(self):
        zev = factories.ZevFactory()
        grid = static_tariff(zev)
        TariffPeriod.objects.create(tariff=grid, price_chf_per_kwh=None, percentage=Decimal("50"))
        factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.10")
        local = factories.percentage_tariff(zev)
        day = date(2026, 1, 1)

        summaries = build_tariff_display_summaries(list(zev.tariffs.prefetch_related("periods")), as_of=day)

        assert summaries.percentage_bases[local.pk].as_dict() == {
            "price_chf_per_kwh": None, "dynamic_status": None, "reference_date": day.isoformat(),
        }

    def test_percentage_bases_share_one_source_query_but_not_a_reference_date(self, django_assert_max_num_queries):
        zev = factories.ZevFactory()
        source = make_source()
        grid = dynamic_tariff(zev, source)
        past = static_tariff(zev, name="Local", energy_type="local", billing_mode="percentage_of_energy",
                             percentage=50, valid_to=date(2026, 6, 30))
        current = static_tariff(zev, name="Local", energy_type="local", billing_mode="percentage_of_energy",
                                percentage=50, valid_from=date(2026, 7, 1))
        store(source, datetime(2026, 6, 30, tzinfo=UTC), "0.1")
        store(source, datetime(2026, 9, 12, tzinfo=UTC), "0.9")
        tariffs = list(zev.tariffs.prefetch_related("periods"))
        # One shared source needs at most a coverage lookup and a price-point query.
        with django_assert_max_num_queries(2):
            summaries = build_tariff_display_summaries(tariffs, as_of=date(2026, 9, 12))
        reloaded = list(zev.tariffs.prefetch_related("periods"))
        with django_assert_max_num_queries(0):
            rows = TariffSerializer(reloaded, many=True, context={"display_summaries": summaries}).data
        payload = {row["id"]: row for row in rows}
        assert payload[str(past.pk)]["percentage_base_summary"] == {
            "price_chf_per_kwh": "0.10000", "dynamic_status": "partial", "reference_date": "2026-06-30",
        }
        assert payload[str(current.pk)]["percentage_base_summary"]["price_chf_per_kwh"] == "0.90000"
        assert payload[str(current.pk)]["dynamic_price_summary"] is None
        assert payload[str(grid.pk)]["dynamic_price_summary"]["average_chf_per_kwh"] == "0.90000"
        assert payload[str(grid.pk)]["percentage_base_summary"] is None

    def test_batch_summaries_are_keyed_by_persistent_tariff_id(self, django_assert_num_queries):
        zev = factories.ZevFactory()
        source = make_source()
        old = dynamic_tariff(zev, source, valid_to=date(2026, 1, 31))
        current = dynamic_tariff(zev, source, valid_from=date(2026, 9, 1))
        store(source, datetime(2026, 1, 31, tzinfo=UTC), "0.1")
        store(source, datetime(2026, 5, 1, tzinfo=UTC), "9.0")
        store(source, datetime(2026, 9, 12, tzinfo=UTC), "0.3")
        with django_assert_num_queries(2):
            summaries = summarize_requests({
                tariff.pk: (tariff, date(2026, 9, 12)) for tariff in [old, current]
            })
        assert summaries[Tariff.objects.get(pk=old.pk).pk].average_chf_per_kwh == Decimal("0.1")
        assert summaries[current.pk].average_chf_per_kwh == Decimal("0.3")

    def test_a_dynamic_tariff_with_no_data_makes_the_base_unavailable(self):
        zev = factories.ZevFactory()
        tariff = dynamic_tariff(zev, make_source())

        assert display_grid_base_summary(
            [tariff], as_of=date(2026, 1, 1)
        ).price_chf_per_kwh is None

    def test_a_dynamic_tariff_contributes_its_average(self):
        zev = factories.ZevFactory()
        source = make_source()
        tariff = dynamic_tariff(zev, source)
        store(source, datetime(2026, 1, 1, 10, tzinfo=UTC), "0.30000")
        store(source, datetime(2026, 1, 1, 11, tzinfo=UTC), "0.10000")

        assert display_grid_base_summary(
            [tariff], as_of=date(2026, 1, 1)
        ).price_chf_per_kwh == Decimal("0.20000")

    def test_a_dynamic_and_a_static_grid_tariff_sum_together(self):
        # A community's grid sheet often has more than one active row — the
        # Arbeitspreis on a static tariff, Netznutzung gone dynamic.
        zev = factories.ZevFactory()
        static = static_tariff(zev, name="Arbeitspreis")
        TariffPeriod.objects.create(tariff=static, price_chf_per_kwh=Decimal("0.13600"))
        source = make_source()
        dynamic = dynamic_tariff(zev, source, name="Netznutzung")
        store(source, datetime(2026, 1, 1, 10, tzinfo=UTC), "0.10400")

        assert display_grid_base_summary(
            [static, dynamic], as_of=date(2026, 1, 1)
        ).price_chf_per_kwh == Decimal("0.24000")


class TestGridBaseFlags:
    def test_a_dynamic_tariff_is_flagged_dynamic_not_multiband(self):
        # The two need different footnote text — see tariff_overview.py's
        # _price_row_for_percentage_tariff — so they must not be conflated.
        zev = factories.ZevFactory()
        tariff = dynamic_tariff(zev, make_source())

        assert grid_base_is_multiband([tariff]) is False

    def test_a_single_band_static_tariff_is_neither(self):
        zev = factories.ZevFactory()
        tariff = static_tariff(zev)
        TariffPeriod.objects.create(tariff=tariff, price_chf_per_kwh=Decimal("0.20000"))

        assert grid_base_is_multiband([tariff]) is False

    def test_a_multiband_static_tariff_is_flagged_multiband_not_dynamic(self):
        zev = factories.ZevFactory()
        tariff = static_tariff(zev)
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.HIGH, price_chf_per_kwh=Decimal("0.30000"),
            time_from=time(6, 0), time_to=time(22, 0),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.LOW, price_chf_per_kwh=Decimal("0.10000"),
            time_from=time(22, 0), time_to=time(23, 59, 59),
        )

        assert grid_base_is_multiband([tariff]) is True


@pytest.mark.parametrize("page_size", [1, 100])
def test_plain_list_batches_percentage_bases_including_grids_outside_the_page(
    owner_client, owner_user, monkeypatch, page_size
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from tariffs.views import TariffViewSet
    from zev.models import ZevAccessGrant

    zev = factories.ZevFactory(owner=owner_user)
    # The request runs on a patched "today" in the past; start the owner's
    # manager grant (created on the real today) before it (#761).
    ZevAccessGrant.objects.filter(zev=zev).update(valid_from=date(2026, 1, 1))
    source = make_source()
    grid = dynamic_tariff(zev, source, name="Z grid")
    other_grid = static_tariff(factories.ZevFactory(), name="Other grid")
    TariffPeriod.objects.create(tariff=other_grid, price_chf_per_kwh=Decimal("0.25000"))
    for name in ["A local", "B local", "C local"]:
        static_tariff(
            zev, name=name, energy_type="local", billing_mode="percentage_of_energy", percentage=50
        )
    store(source, datetime(2026, 9, 12, tzinfo=UTC), "0.9")

    class TestPagination(TariffViewSet.pagination_class):
        pass

    TestPagination.page_size = page_size
    monkeypatch.setattr(TariffViewSet, "pagination_class", TestPagination)
    monkeypatch.setattr("django.utils.timezone.localdate", lambda: date(2026, 9, 12))
    with CaptureQueriesContext(connection) as queries:
        response = owner_client.get("/api/v1/tariffs/tariffs/")
    assert response.status_code == 200
    assert response.data["count"] == 4
    rows = response.data["results"]
    if page_size == 1:
        assert [row["name"] for row in rows] == ["A local"]
        assert str(grid.pk) not in {row["id"] for row in rows}
    percentages = [row for row in rows if row["billing_mode"] == BillingMode.PERCENTAGE_OF_ENERGY]
    assert len(percentages) == min(page_size, 3)
    expected_base = {
        "price_chf_per_kwh": "0.90000", "dynamic_status": "partial", "reference_date": "2026-09-12",
    }
    assert all(row["percentage_base_summary"] == expected_base for row in percentages)
    assert sum(DynamicPricePoint._meta.db_table in query["sql"] for query in queries) == 1

    detail = owner_client.get(f"/api/v1/tariffs/tariffs/{percentages[0]['id']}/")
    assert detail.status_code == 200
    assert detail.data["percentage_base_summary"] == expected_base
    assert owner_client.get(f"/api/v1/tariffs/tariffs/{other_grid.pk}/").status_code == 404


# ---------------------------------------------------------------------------
# Statutory premium (feed-in premium spec §11 Phase D)
# ---------------------------------------------------------------------------

#: Zurich calendar quarters, as UTC bounds.
Q4_2026 = (datetime(2026, 9, 30, 22, tzinfo=UTC), datetime(2026, 12, 31, 23, tzinfo=UTC))
Q1_2027 = (Q4_2026[1], datetime(2027, 3, 31, 22, tzinfo=UTC))
Q2_2027 = (Q1_2027[1], datetime(2027, 6, 30, 22, tzinfo=UTC))


def publish(source, *quarters):
    """Seed a synthetic display series, coverage included."""
    if source.api_version == DynamicApiVersion.BFE_MARKET_PRICE:
        return seed_market_display(source, *quarters)
    store_points(source, [PricePoint(start, end, Decimal(price)) for (start, end), price in quarters])


class TestStatutoryPremiumSummary:
    """A premium tariff shows market price plus premium for one published quarter."""

    @pytest.fixture
    def sources(self):
        market = DynamicTariffSource(
            label="Synthetic BFE day-ahead prices", url="https://example.invalid/bfe-market-prices",
            api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN, enabled=True,
        )
        # Only the BFE importer (Phase C) may create this source; tests bypass the gate.
        DynamicTariffSource.objects.bulk_create([market])
        reference = make_source(
            label="BFE reference market price — PV", url=QUARTERLY_URL,
            api_version=DynamicApiVersion.BFE_RMP, tariff_type=EnergyType.FEED_IN, tariff_name="pv",
        )
        return market, reference

    @staticmethod
    def premium_tariff(market, reference, valid_from=date(2026, 10, 1), **overrides) -> Tariff:
        return dynamic_tariff(
            factories.ZevFactory(), market, name="Export", energy_type=EnergyType.FEED_IN,
            feed_in_settlement_confirmed=True,
            valid_from=valid_from, feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM,
            rmp_source=reference, minimum_price_chf_per_kwh=Decimal("0.06000"), **overrides,
        )

    def test_the_last_published_quarter_is_shown_with_its_premium(self, sources):
        market, reference = sources
        publish(reference, (Q4_2026, "0.07000"), (Q1_2027, "0.04210"))
        # A negative market price: a floor would show 0.06000, the premium lifts it to 0.00790.
        publish(market, (Q4_2026, "0.05000"), (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference)

        # Mid-May: the second quarter is still pending.
        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert summary.as_dict() == {
            "status": "complete", "average_chf_per_kwh": "0.00790",
            "reference_from": "2027-01-01", "reference_to": "2027-03-31",
            "quarter": "2027-Q1", "premium_chf_per_kwh": "0.01790",
        }

    def test_market_prices_wait_for_the_reference_price_of_their_quarter(self, sources):
        market, reference = sources
        publish(reference, (Q4_2026, "0.04000"))
        publish(market, (Q4_2026, "0.05000"), (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference)

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 2, 10))

        # Q1's market prices without Q1's reference price: Q4 is the last quarter with both.
        assert (summary.quarter, summary.reference_from, summary.reference_to) == (
            "2026-Q4", date(2026, 10, 1), date(2026, 12, 31),
        )
        assert (summary.premium_chf_per_kwh, summary.average_chf_per_kwh) == (
            Decimal("0.02000"), Decimal("0.07000"),
        )

    def test_a_reference_price_above_the_minimum_adds_no_premium(self, sources):
        market, reference = sources
        publish(reference, (Q1_2027, "0.06350"))
        publish(market, (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 1, 1))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert summary.as_dict()["premium_chf_per_kwh"] == "0.00000"
        assert summary.average_chf_per_kwh == Decimal("-0.01000")

    def test_a_quarter_without_its_quarterly_reference_is_unavailable(self, sources):
        market, reference = sources
        # One month of reference price is not the quarter's: never read as a zero premium.
        publish(reference, ((datetime(2027, 2, 28, 23, tzinfo=UTC), Q1_2027[1]), "0.04210"))
        publish(market, (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 1, 1))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert (summary.status, summary.average_chf_per_kwh, summary.premium_chf_per_kwh, summary.quarter) == (
            "unavailable", None, None, "2027-Q1",
        )

    def test_a_quarter_missing_inside_the_reference_series_is_not_skipped(self, sources):
        market, reference = sources
        publish(reference, (Q4_2026, "0.04000"), (Q2_2027, "0.06350"))
        publish(market, (Q4_2026, "0.05000"), (Q1_2027, "-0.01000"), (Q2_2027, "0.03000"))
        tariff = self.premium_tariff(market, reference, valid_to=date(2027, 3, 31))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 8, 15))

        # Billing refuses Q1 without its reference price, so the display does not fall back to Q4.
        assert (summary.status, summary.quarter, summary.premium_chf_per_kwh) == ("unavailable", "2027-Q1", None)

    def test_a_reference_price_without_market_prices_carries_no_premium(self, sources):
        market, reference = sources
        publish(reference, (Q1_2027, "0.04210"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 1, 1))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert (summary.status, summary.quarter, summary.premium_chf_per_kwh) == ("unavailable", "2027-Q1", None)

    def test_missing_market_prices_leave_a_partial_average_with_the_premium(self, sources):
        market, reference = sources
        publish(reference, (Q1_2027, "0.04210"))
        # January is missing: February and March only.
        publish(market, ((datetime(2027, 1, 31, 23, tzinfo=UTC), Q1_2027[1]), "-0.01000"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 1, 1))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert summary.as_dict() == {
            "status": "partial", "average_chf_per_kwh": "0.00790",
            "reference_from": "2027-01-01", "reference_to": "2027-03-31",
            "quarter": "2027-Q1", "premium_chf_per_kwh": "0.01790",
        }

    def test_a_tariff_starting_mid_quarter_shows_only_its_own_days(self, sources):
        market, reference = sources
        publish(reference, (Q1_2027, "0.04210"))
        publish(market, (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 3, 1))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert (summary.status, summary.quarter, summary.reference_from, summary.reference_to) == (
            "complete", "2027-Q1", date(2027, 3, 1), date(2027, 3, 31),
        )

    def test_no_published_quarter_within_validity_is_unavailable(self, sources):
        market, reference = sources
        publish(reference, (Q4_2026, "0.04000"), (Q1_2027, "0.04210"))
        publish(market, (Q4_2026, "0.05000"), (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 4, 1))

        summary = summarize_dynamic_tariff(tariff, as_of=date(2027, 5, 15))

        assert summary.as_dict() == {
            "status": "unavailable", "average_chf_per_kwh": None, "reference_from": None,
            "reference_to": None, "quarter": None, "premium_chf_per_kwh": None,
        }

    def test_the_tariff_response_carries_the_quarter(self, sources, django_assert_max_num_queries):
        market, reference = sources
        publish(reference, (Q1_2027, "0.04210"))
        publish(market, (Q1_2027, "-0.01000"))
        tariff = self.premium_tariff(market, reference, valid_from=date(2027, 1, 1))
        floor = dynamic_tariff(
            tariff.zev, make_source(tariff_type="feed_in", tariff_name=""), name="Floor",
            energy_type=EnergyType.FEED_IN, valid_from=date(2026, 10, 1), valid_to=date(2026, 12, 31),
            minimum_price_chf_per_kwh=Decimal("0.08000"),
        )
        tariffs = list(tariff.zev.tariffs.prefetch_related("periods"))

        # Coverage, one query per price series, and the reference prices in one.
        with django_assert_max_num_queries(4):
            summaries = build_tariff_display_summaries(tariffs, as_of=date(2027, 5, 15))
        rows = {
            row["id"]: row["dynamic_price_summary"]
            for row in TariffSerializer(tariffs, many=True, context={"display_summaries": summaries}).data
        }

        # A schema can validate an object while silently omitting newly added fields.
        schema = openapi_snapshot()["components"]["schemas"]["DynamicPriceSummary"]
        validator = snapshot_validator(schema)
        for summary in rows.values():
            assert set(summary) == set(schema["properties"]) == set(schema["required"])
            validator.validate(summary)

        assert rows[str(tariff.pk)]["quarter"] == "2027-Q1"
        assert rows[str(tariff.pk)]["premium_chf_per_kwh"] == "0.01790"
        assert (rows[str(floor.pk)]["quarter"], rows[str(floor.pk)]["premium_chf_per_kwh"]) == (None, None)
