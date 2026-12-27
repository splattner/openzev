"""Full-quarter writes use synthetic sources created only in the test database."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest

from invoices.engine import DynamicPriceGapError, QuarterlyRmpMissingError, generate_invoice, preflight_invoice_generation
from metering.models import MeterReading, ReadingDirection
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.discovery import discover_endpoint
from tariffs.dynamic.fetch import coverage_gaps, refresh_source
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource, FetchStatus
from tariffs.dynamic.protocol import parse_tariff_response
from tariffs.dynamic.services import create_or_reuse_source, recheck_source_capabilities
from tariffs.dynamic.storage import BilledPriceChanged, PriceSeriesConflict, store_market_quarter, store_points
from tariffs.dynamic.testdata.market_prices import BOUNDARIES, synthetic_quarter
from tariffs.dynamic.vse_v1 import DynamicTariffResponseError, PricePoint
from tariffs.tasks import refresh_dynamic_tariff_sources
from testing import factories
from testing.feed_in import feed_in_tariff, make_premium_sources
from zev.models import MeteringPointType

pytestmark = pytest.mark.django_db


def test_market_quarter_is_idempotent_with_exact_signed_prices_and_extent():
    source, reference = make_premium_sources()
    rows = synthetic_quarter(4)
    assert store_market_quarter(source, year=2027, quarter=4, intervals=rows) == 8836
    source.refresh_from_db()
    assert (source.covers_from, source.covers_to) == BOUNDARIES[3:]
    assert coverage_gaps(source, *BOUNDARIES[3:]) == []
    first = source.points.order_by("valid_from").first()
    assert first.price_chf_per_kwh == Decimal("-0.03875")
    assert source.points.get(valid_from=rows[1].valid_from).price_chf_per_kwh == 0
    assert store_market_quarter(source, year=2027, quarter=4, intervals=reversed(rows)) == 0
    first.refresh_from_db()
    assert not reference.points.exists()

    rows[1] = replace(rows[1], price=Decimal("-1.23"))
    assert store_market_quarter(source, year=2027, quarter=4, intervals=rows) == 1
    assert source.points.count() == len(rows)
    assert source.points.get(valid_from=rows[1].valid_from).price_chf_per_kwh == Decimal("-0.00123")


def test_incomplete_quarter_leaves_other_quarters_and_extent_intact():
    source, _ = make_premium_sources()
    store_market_quarter(source, year=2027, quarter=1, intervals=synthetic_quarter(1))
    with pytest.raises(DynamicTariffResponseError, match="Missing market interval"):
        store_market_quarter(source, year=2027, quarter=2, intervals=synthetic_quarter(2)[:-1])
    source.refresh_from_db()
    assert (source.covers_from, source.covers_to) == BOUNDARIES[:2]
    assert source.points.count() == 8636


def test_failure_after_writing_prices_rolls_back_the_quarter():
    source, _ = make_premium_sources()
    rows = synthetic_quarter(1)
    insert = DynamicPricePoint.objects.bulk_create

    def write_then_fail(*args, **kwargs):
        insert(*args, **kwargs)
        assert source.points.count() == len(rows)
        raise RuntimeError("interrupted import")

    with patch.object(DynamicPricePoint.objects, "bulk_create", side_effect=write_then_fail):
        with pytest.raises(RuntimeError, match="interrupted import"):
            store_market_quarter(source, year=2027, quarter=1, intervals=rows)
    source.refresh_from_db()
    assert source.covers_from is source.covers_to is None
    assert not source.points.exists()


@pytest.fixture
def march_export(monkeypatch):
    monkeypatch.setattr("tariffs.dynamic.protocol.BFE_MARKET_BILLING_RELEASED", True)
    market, reference = make_premium_sources()
    tariff = feed_in_tariff(market, reference)
    rows = synthetic_quarter(1)
    period = date(2027, 3, 1), date(2027, 3, 31)
    participant = factories.ParticipantFactory(zev=tariff.zev, valid_from=period[0])
    meter = factories.assignment_for(participant, meter_type=MeteringPointType.PRODUCTION).metering_point
    MeterReading.objects.create(
        metering_point=meter, timestamp=rows[-1].valid_from, energy_kwh=Decimal("1"), direction=ReadingDirection.OUT,
    )
    return market, reference, participant, period, rows


def test_both_series_are_required_to_price_the_export(march_export):
    market, _, participant, period, rows = march_export
    with pytest.raises(DynamicTariffResponseError):
        store_market_quarter(market, year=2027, quarter=1, intervals=rows[1:])
    assert not market.points.exists()
    with pytest.raises(DynamicPriceGapError):
        preflight_invoice_generation(participant.zev, *period)
    store_market_quarter(market, year=2027, quarter=1, intervals=rows)
    with pytest.raises(QuarterlyRmpMissingError):
        generate_invoice(participant, *period)
    assert not participant.invoices.exists()


def test_frozen_price_refuses_the_whole_revision_including_unbilled_changes(march_export):
    market, reference, participant, period, rows = march_export
    store_market_quarter(market, year=2027, quarter=1, intervals=rows)
    store_points(reference, [PricePoint(*BOUNDARIES[:2], Decimal("0.04210"))])
    preflight_invoice_generation(participant.zev, *period)
    invoice = generate_invoice(participant, *period)
    # 0.09120 market price + 0.01790 premium on the last quarter-hour.
    assert invoice.items.get().total_chf == Decimal("-0.11")
    evidence = invoice.dynamic_evidence.values_list("source_id", "evidence_from", "evidence_to")
    expected = {(pk, datetime(2027, 2, 28, 23, tzinfo=UTC), BOUNDARIES[1]) for pk in (market.pk, reference.pk)}
    assert set(evidence) == expected
    assert store_market_quarter(market, year=2027, quarter=1, intervals=rows) == 0
    # The invoice freezes March, while a January-only correction can commit.
    rows[0] = replace(rows[0], price=Decimal("10"))
    assert store_market_quarter(market, year=2027, quarter=1, intervals=rows) == 1
    rows[0] = replace(rows[0], price=Decimal("11"))
    rows[-1] = replace(rows[-1], price=Decimal("22"))
    with pytest.raises(BilledPriceChanged):
        store_market_quarter(market, year=2027, quarter=1, intervals=rows)
    assert market.points.get(valid_from=rows[0].valid_from).price_chf_per_kwh == Decimal("0.01000")
    assert market.points.get(valid_from=rows[-1].valid_from).price_chf_per_kwh == Decimal("0.09120")
    assert set(evidence.all()) == expected


def test_deleted_source_refuses_points_from_an_in_flight_fetch():
    _, reference = make_premium_sources()
    DynamicTariffSource.objects.filter(pk=reference.pk).delete()
    with pytest.raises(PriceSeriesConflict, match="no longer exists"):
        store_points(reference, [PricePoint(*BOUNDARIES[:2], Decimal("0.04210"))])


def test_scheduled_refresh_only_queues_the_supported_reference_feed():
    _, reference = make_premium_sources()
    with patch("tariffs.tasks.fetch_dynamic_prices.delay") as delay:
        refresh_dynamic_tariff_sources()
    delay.assert_called_once_with(str(reference.pk))


def test_same_price_cannot_preserve_a_noncanonical_stored_market_boundary():
    source, _ = make_premium_sources()
    rows = synthetic_quarter(1)
    source.points.create(
        valid_from=rows[0].valid_from, valid_to=rows[0].valid_from + timedelta(minutes=5),
        price_chf_per_kwh=Decimal("-0.03875"),
    )
    with pytest.raises(PriceSeriesConflict, match="quarter-hour grid"):
        store_market_quarter(source, year=2027, quarter=1, intervals=rows)
    assert source.points.count() == 1


def test_storage_checks_the_locked_source_and_refuses_generic_market_writes():
    market, reference = make_premium_sources()
    rows = synthetic_quarter(1)
    reference.api_version = DynamicApiVersion.BFE_MARKET_PRICE
    with pytest.raises(PriceSeriesConflict):
        store_market_quarter(reference, year=2027, quarter=1, intervals=rows)
    market.api_version = DynamicApiVersion.BFE_RMP
    with pytest.raises(PriceSeriesConflict):
        store_points(market, [PricePoint(*BOUNDARIES[:2], Decimal("0.05"))])
    DynamicTariffSource.objects.filter(pk=market.pk).update(tariff_type="grid")
    with pytest.raises(PriceSeriesConflict):
        store_market_quarter(market, year=2027, quarter=1, intervals=rows)
    assert not market.points.exists()
    assert not reference.points.exists()


def test_reserved_source_cannot_probe_reuse_parse_or_download_even_if_a_row_exists():
    market, _ = make_premium_sources()
    with patch("tariffs.importers.remote._download") as download:
        for operation in (
            lambda: discover_endpoint(market.url, api_version=market.api_version),
            lambda: create_or_reuse_source(
                label=market.label, url=market.url, api_version=market.api_version,
                tariff_type=market.tariff_type, tariff_name=market.tariff_name,
            ),
            lambda: recheck_source_capabilities(market),
            lambda: parse_tariff_response({}, api_version=market.api_version, tariff_type=market.tariff_type),
        ):
            with pytest.raises(DynamicTariffResponseError) as error:
                operation()
            assert error.value.code == "bfe_market_price_unavailable"
        with pytest.raises(PriceSeriesConflict):
            refresh_source(market)
        download.assert_not_called()
    market.refresh_from_db()
    assert market.last_fetch_status == FetchStatus.FAILED
    assert market.last_fetch_diagnostics == [{"code": "bfe_market_price_unavailable", "params": {}}]
    assert market.url not in market.last_fetch_error
    assert not market.points.exists()
