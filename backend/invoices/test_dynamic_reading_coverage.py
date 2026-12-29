"""Ordinary dynamic prices must cover the whole stored reading interval."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

import openpyxl
import pytest

from allocation.errors import AllocationError
from allocation.validity import period_end_exclusive_dt, period_start_dt
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from metering.testing import preview_csv, upload_csv
from tariffs.models import EnergyType, TariffCategory
from testing import factories
from zev.models import AllocationMode, MeteringPointType

from .engine import (
    DynamicPriceGapError,
    DynamicPriceOverlapError,
    DynamicReadingIntervalError,
    DynamicReadingPriceChangeError,
    InvoiceGenerationContext,
    TariffResolver,
    generate_invoice,
    preflight_invoice_generation,
)
from .models import Invoice
from .test_dynamic_pricing import dynamic_tariff, make_source, store

pytestmark = pytest.mark.django_db

DAY = date(2026, 1, 15)
NOON = datetime(2026, 1, 15, 11, tzinfo=timezone.utc)


def add_reading(
    assignment, timestamp=NOON, *, resolution=ReadingResolution.HOURLY, direction=ReadingDirection.IN, kwh="4",
):
    return MeterReading.objects.create(
        metering_point=assignment.metering_point,
        timestamp=timestamp,
        resolution=resolution,
        direction=direction,
        energy_kwh=Decimal(kwh),
    )


def submit_generation(client, participant, path):
    payload = {"period_start": DAY.isoformat(), "period_end": (DAY + timedelta(days=1)).isoformat()}
    if path == "generate":
        payload["participant_id"] = str(participant.pk)
    else:
        payload["zev_id"] = str(participant.zev_id)
    return client.post(f"/api/v1/invoices/invoices/{path}/", payload)


def _hourly_consumption_profile(meter_id, extension):
    header = ["meter_id", "timestamp", *(f"{hour:02d}:00" for hour in range(24))]
    values = [0] * 24
    values[12] = 4  # Swiss noon is 11:00 UTC in January.
    row = [meter_id, DAY, *values]
    if extension == "csv":
        return (",".join(header) + "\n" + ",".join(map(str, row)) + "\n").encode()

    workbook = openpyxl.Workbook()
    workbook.active.append(header)
    workbook.active.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("minutes,resolution", [(30, ReadingResolution.HALF_HOUR), (60, ReadingResolution.HOURLY)])
def test_standard_import_cannot_bill_only_the_first_quarter(owner_client, participant, minutes, resolution):
    meter = factories.assignment_for(participant).metering_point
    data = ("meter_id,timestamp,energy_kwh\n" + "".join(
        f"{meter.meter_id},{DAY} {minute // 60:02d}:{minute % 60:02d},4\n" for minute in range(0, 1440, minutes)
    )).encode()
    preview = preview_csv(owner_client, "hourly.csv", data, zev_id=participant.zev_id)
    upload = upload_csv(owner_client, "hourly.csv", data, zev_id=participant.zev_id)
    assert preview.data["errors"] == upload.data["errors"] == []
    assert upload.data["rows_imported"] == 1440 // minutes

    source = make_source()
    dynamic_tariff(participant.zev, source)
    for quarter in range(96):
        store(source, period_start_dt(DAY) + timedelta(minutes=15 * quarter), "0.50" if quarter % 4 else "0.10")

    with pytest.raises(DynamicReadingPriceChangeError):
        generate_invoice(participant, DAY, DAY)
    assert not participant.invoices.exists()
    assert preview.data["interval_minutes"] == minutes
    assert set(meter.readings.values_list("resolution", flat=True)) == {resolution}


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_hourly_consumption_upload_requires_one_grid_rate_for_the_whole_hour(owner_client, participant, extension):
    meter = factories.assignment_for(participant).metering_point
    upload = upload_csv(
        owner_client, f"consumption.{extension}", _hourly_consumption_profile(meter.meter_id, extension),
        zev_id=participant.zev_id, format_profile="daily_15min", col_energy_start="00:00",
        interval_minutes=60, values_count=24,
    )
    assert upload.status_code == 201, upload.data
    assert upload.data["rows_imported"] == 24, upload.data
    assert set(meter.readings.values_list("resolution", flat=True)) == {ReadingResolution.HOURLY}
    assert meter.readings.get(energy_kwh=4).timestamp == NOON

    source = make_source()
    tariff = dynamic_tariff(participant.zev, source)
    for quarter, price in enumerate(["0.10", "0.20", "0.30", "0.40"]):
        store(source, NOON + timedelta(minutes=15 * quarter), price)

    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        for path in ("generate-all", "generate"):
            response = submit_generation(owner_client, participant, path)
            assert response.status_code == 409, response.data
            assert response.data["code"] == "dynamic_reading_price_change"
            assert response.data["tariff_id"] == str(tariff.pk)
            assert response.data["source_id"] == str(source.pk)
            assert datetime.fromisoformat(response.data["reading_at"]) == NOON
            assert datetime.fromisoformat(response.data["price_changed_at"]) == NOON + timedelta(minutes=15)
        queue.assert_not_called()
        assert not participant.invoices.exists()

        source.points.update(price_chf_per_kwh=Decimal("0.20"))
        response = submit_generation(owner_client, participant, "generate-all")
        assert response.status_code == 202, response.data
        queue.assert_called_once()

    response = submit_generation(owner_client, participant, "generate")
    assert response.status_code == 201, response.data
    invoice = participant.invoices.get()
    assert invoice.total_grid_kwh == Decimal("4")
    assert invoice.subtotal_chf == Decimal("0.80")


@pytest.mark.parametrize("path", ["generate", "generate-all"])
@pytest.mark.parametrize(
    ("points", "missing_minutes"),
    [
        ([(0, "0.10")], 15),
        ([(0, "0.10"), (30, "0.10"), (45, "0.10")], 15),
        ([(0, "0.10"), (15, "0.20"), (45, "0.40")], 30),
    ],
    ids=["missing-tail", "interior-gap", "gap-after-price-change"],
)
def test_hourly_grid_reading_reports_the_first_price_gap(owner_client, participant, path, points, missing_minutes):
    add_reading(factories.assignment_for(participant))
    source = make_source()
    tariff = dynamic_tariff(participant.zev, source)
    for minutes, price in points:
        store(source, NOON + timedelta(minutes=minutes), price)

    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        response = submit_generation(owner_client, participant, path)

    assert response.status_code == 409, response.json()
    assert response.json()["code"] == "dynamic_price_gap"
    assert response.json()["tariff_id"] == str(tariff.pk)
    assert response.json()["source_id"] == str(source.pk)
    assert datetime.fromisoformat(response.json()["missing_at"]) == NOON + timedelta(minutes=missing_minutes)
    queue.assert_not_called()
    assert not Invoice.objects.filter(participant=participant).exists()


def test_hourly_import_and_quarter_hour_export_cannot_share_the_billing_pool(owner_client, owner_user):
    participant = factories.ParticipantFactory(zev=factories.ZevFactory(owner=owner_user))
    add_reading(factories.assignment_for(participant))
    producer = factories.assignment_for(participant, meter_type=MeteringPointType.PRODUCTION)
    add_reading(producer, resolution=ReadingResolution.FIFTEEN_MIN, direction=ReadingDirection.OUT)
    producer.delete()  # Unassigned meters also feed the physical pool.
    source = make_source()
    dynamic_tariff(participant.zev, source)
    store(source, NOON, "0.20")

    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        for path in ("generate", "generate-all"):
            response = submit_generation(owner_client, participant, path)
            assert response.status_code == 400, response.json()
            assert "Mixed reading resolutions" in response.json()["error"]
        queue.assert_not_called()

    with pytest.raises(AllocationError, match="Mixed reading resolutions"):
        generate_invoice(participant, DAY, DAY)
    assert not Invoice.objects.filter(participant=participant).exists()


def test_a_restored_nested_price_cannot_be_silently_ignored(owner_client, owner_user):
    participant = factories.ParticipantFactory(zev=factories.ZevFactory(owner=owner_user))
    add_reading(factories.assignment_for(participant))
    source = make_source()
    dynamic_tariff(participant.zev, source)
    store(source, NOON, "0.20", minutes=60)
    overlap_at = NOON + timedelta(minutes=15)
    store(source, overlap_at, "0.90")

    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        for path in ("generate", "generate-all"):
            response = submit_generation(owner_client, participant, path)
            assert response.status_code == 409, response.json()
            assert response.json()["code"] == "dynamic_price_overlap"
            assert response.json()["source_id"] == str(source.pk)
            assert datetime.fromisoformat(response.json()["overlap_at"]) == overlap_at
        queue.assert_not_called()

    with pytest.raises(DynamicPriceOverlapError):
        generate_invoice(participant, DAY, DAY)
    assert not Invoice.objects.filter(participant=participant).exists()


@pytest.mark.parametrize(
    ("resolution", "points"),
    [
        (ReadingResolution.HOURLY, [(0, 60)]),
        (ReadingResolution.HOURLY, [(0, 15), (15, 15), (30, 15), (45, 15)]),
        (ReadingResolution.HOURLY, [(-15, 30), (15, 60)]),
        (ReadingResolution.FIFTEEN_MIN, [(-15, 60)]),
    ],
    ids=["hourly-source", "equal-quarters", "unaligned-source-intervals", "quarter-inside-hour"],
)
def test_fully_covered_reading_bills_at_its_effective_price(resolution, points):
    participant = factories.ParticipantFactory()
    add_reading(factories.assignment_for(participant), resolution=resolution)
    source = make_source()
    dynamic_tariff(participant.zev, source)
    for offset, minutes in points:
        store(source, NOON + timedelta(minutes=offset), "0.20", minutes=minutes)
    # A different rate at the exclusive end of coverage is outside the reading.
    last_offset, last_minutes = points[-1]
    store(source, NOON + timedelta(minutes=last_offset + last_minutes), "0.40")

    preflight_invoice_generation(participant.zev, DAY, DAY)
    invoice = generate_invoice(participant, DAY, DAY)

    assert invoice.total_grid_kwh == Decimal("4")
    assert invoice.subtotal_chf == Decimal("0.80")


@pytest.mark.parametrize("allocation_mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
def test_feed_in_uses_the_effective_price_after_the_floor(allocation_mode):
    participant = factories.ParticipantFactory()
    assignment = factories.assignment_for(participant, meter_type=MeteringPointType.PRODUCTION)
    assignment.allocation_mode = allocation_mode
    assignment.save(update_fields=["allocation_mode"])
    add_reading(assignment, direction=ReadingDirection.OUT)
    source = make_source(tariff_type=EnergyType.FEED_IN)
    tariff = dynamic_tariff(
        participant.zev, source, energy_type=EnergyType.FEED_IN, category=TariffCategory.ENERGY,
        minimum_price_chf_per_kwh=Decimal("0.10"),
    )
    for offset, price in enumerate(["-0.05", "0.06", "0.08", "0.10"]):
        store(source, NOON + timedelta(minutes=15 * offset), price)

    preflight_invoice_generation(participant.zev, DAY, DAY)
    assert generate_invoice(participant, DAY, DAY).subtotal_chf == Decimal("-0.40")

    tariff.minimum_price_chf_per_kwh = Decimal("0.08")
    tariff.save(update_fields=["minimum_price_chf_per_kwh"])
    with pytest.raises(DynamicReadingPriceChangeError):
        preflight_invoice_generation(participant.zev, DAY, DAY)
    with pytest.raises(DynamicReadingPriceChangeError):
        generate_invoice(participant, DAY, DAY)


@pytest.mark.parametrize("allocation_mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
def test_local_percentage_tariff_checks_the_ordinary_dynamic_grid_base(allocation_mode):
    participant = factories.ParticipantFactory()
    assignment = factories.assignment_for(participant)
    assignment.allocation_mode = allocation_mode
    assignment.save(update_fields=["allocation_mode"])
    add_reading(assignment)
    add_reading(
        factories.assignment_for(participant, meter_type=MeteringPointType.PRODUCTION),
        direction=ReadingDirection.OUT,
    )
    source = make_source()
    dynamic_tariff(participant.zev, source)
    factories.percentage_tariff(participant.zev, energy_type=EnergyType.LOCAL, percentage="50")
    store(source, NOON, "0.20", minutes=30)
    store(source, NOON + timedelta(minutes=30), "0.30", minutes=30)

    with pytest.raises(DynamicReadingPriceChangeError):
        preflight_invoice_generation(participant.zev, DAY, DAY)
    with pytest.raises(DynamicReadingPriceChangeError):
        generate_invoice(participant, DAY, DAY)


def test_unpriceable_feed_in_comparison_does_not_block_a_local_sale():
    participant = factories.ParticipantFactory()
    add_reading(factories.assignment_for(participant))
    add_reading(
        factories.assignment_for(participant, meter_type=MeteringPointType.PRODUCTION),
        direction=ReadingDirection.OUT,
    )
    factories.flat_tariff(participant.zev, energy_type=EnergyType.LOCAL)
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(participant.zev, source, energy_type=EnergyType.FEED_IN, category=TariffCategory.ENERGY)
    store(source, NOON, "0.20", minutes=30)
    store(source, NOON + timedelta(minutes=30), "0.30", minutes=30)

    preflight_invoice_generation(participant.zev, DAY, DAY)
    invoice = generate_invoice(participant, DAY, DAY)

    assert invoice.total_feed_in_kwh == 0
    assert invoice.total_local_sold_kwh == Decimal("4")
    assert invoice.local_sale_feed_in_chf is None


def test_rate_cache_distinguishes_reading_resolutions_at_the_same_instant():
    participant = factories.ParticipantFactory()
    source = make_source()
    tariff = dynamic_tariff(participant.zev, source)
    store(source, NOON, "0.20")
    context = InvoiceGenerationContext.build(participant.zev, DAY, DAY)
    resolver = TariffResolver([tariff], generation_context=context)

    energy, _ = resolver.rates(EnergyType.GRID, NOON, DAY, reading_resolution=ReadingResolution.FIFTEEN_MIN)
    assert energy == ((tariff.pk, Decimal("0.20"), None),)
    with pytest.raises(DynamicPriceGapError):
        resolver.rates(EnergyType.GRID, NOON, DAY, reading_resolution=ReadingResolution.HOURLY)


@pytest.mark.parametrize(("day", "hours"), [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)])
def test_daily_reading_requires_its_full_swiss_civil_day(day, hours):
    participant = factories.ParticipantFactory()
    source = make_source()
    dynamic_tariff(participant.zev, source)
    start = period_start_dt(day)
    add_reading(factories.assignment_for(participant), start, resolution=ReadingResolution.DAILY)
    store(source, start, "0.20", minutes=60 * (hours - 1))

    with pytest.raises(DynamicPriceGapError) as gap:
        preflight_invoice_generation(participant.zev, day, day)
    assert gap.value.missing_at == start + timedelta(hours=hours - 1)
    store(source, gap.value.missing_at, "0.20", minutes=60)

    preflight_invoice_generation(participant.zev, day, day)
    assert generate_invoice(participant, day, day).subtotal_chf == Decimal("0.80")


@pytest.mark.parametrize("boundary", ["invoice", "tariff"])
@pytest.mark.parametrize("minutes_before_end", [30, 60])
def test_reading_must_fit_the_billing_window(boundary, minutes_before_end):
    participant = factories.ParticipantFactory()
    source = make_source()
    dynamic_tariff(participant.zev, source, valid_to=DAY if boundary == "tariff" else None)
    timestamp = period_end_exclusive_dt(DAY) - timedelta(minutes=minutes_before_end)
    add_reading(factories.assignment_for(participant), timestamp)
    store(source, timestamp, "0.20", minutes=60)
    invoice_end = DAY if boundary == "invoice" else DAY + timedelta(days=1)

    if minutes_before_end == 60:
        preflight_invoice_generation(participant.zev, DAY, invoice_end)
        assert generate_invoice(participant, DAY, invoice_end).subtotal_chf == Decimal("0.80")
    else:
        with pytest.raises(DynamicReadingIntervalError) as preflight:
            preflight_invoice_generation(participant.zev, DAY, invoice_end)
        with pytest.raises(DynamicReadingIntervalError) as generation:
            generate_invoice(participant, DAY, invoice_end)
        assert preflight.value.reason == generation.value.reason == "outside_billing_window"


def _malformed_reading_setup(resolution):
    participant = factories.ParticipantFactory()
    source = make_source()
    dynamic_tariff(participant.zev, source)
    store(source, NOON, "0.20", minutes=60)
    add_reading(factories.assignment_for(participant), resolution=resolution)
    return participant


def test_misaligned_daily_reading_reports_its_reason():
    participant = _malformed_reading_setup(ReadingResolution.DAILY)

    with pytest.raises(DynamicReadingIntervalError) as preflight:
        preflight_invoice_generation(participant.zev, DAY, DAY)
    with pytest.raises(DynamicReadingIntervalError) as generation:
        generate_invoice(participant, DAY, DAY)
    assert preflight.value.as_dict()["reason"] == generation.value.as_dict()["reason"] == "daily_start"


def test_unrecognized_resolution_is_refused_before_dynamic_pricing():
    participant = _malformed_reading_setup("unknown")

    with pytest.raises(AllocationError, match="Unsupported reading resolutions"):
        preflight_invoice_generation(participant.zev, DAY, DAY)
    with pytest.raises(AllocationError, match="Unsupported reading resolutions"):
        generate_invoice(participant, DAY, DAY)


def test_hourly_reading_uses_elapsed_time_during_the_repeated_swiss_hour():
    day = date(2026, 10, 25)
    first_hour = datetime(2026, 10, 25, 0, tzinfo=timezone.utc)
    second_hour = first_hour + timedelta(hours=1)
    participant = factories.ParticipantFactory()
    source = make_source()
    dynamic_tariff(participant.zev, source)
    assignment = factories.assignment_for(participant)
    add_reading(assignment, first_hour)
    add_reading(assignment, second_hour)
    store(source, first_hour, "0.20", minutes=60)
    store(source, second_hour, "0.30", minutes=60)

    preflight_invoice_generation(participant.zev, day, day)
    assert generate_invoice(participant, day, day).subtotal_chf == Decimal("2.00")


def assert_price_gap_before_queueing(client, participant, source):
    with pytest.raises(DynamicPriceGapError) as gap:
        generate_invoice(participant, DAY, DAY + timedelta(days=1))
    assert gap.value.source_id == source.pk
    assert gap.value.missing_at == NOON
    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        response = submit_generation(client, participant, "generate-all")
    assert response.status_code == 409, response.json()
    assert response.json() == gap.value.as_dict()
    queue.assert_not_called()


@pytest.mark.parametrize("allocation_mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
def test_positive_grid_remainder_blocks_generation_before_queueing(owner_client, owner_user, allocation_mode):
    zev = factories.ZevFactory(owner=owner_user)
    participant = factories.ParticipantFactory(zev=zev)
    other = factories.ParticipantFactory(zev=zev)
    # 3 * (1 / 3) leaves a positive grid remainder before invoice rounding.
    draw = factories.MeteringPointAssignmentFactory(
        participant=participant, metering_point__zev=zev, allocation_mode=allocation_mode,
    )
    add_reading(draw, kwh="1")
    add_reading(factories.assignment_for(other), kwh="2")
    producer = factories.assignment_for(other, meter_type=MeteringPointType.PRODUCTION)
    add_reading(producer, direction=ReadingDirection.OUT, kwh="3")
    source = make_source()
    dynamic_tariff(zev, source)

    assert_price_gap_before_queueing(owner_client, participant, source)


def test_only_an_actual_export_requires_a_feed_in_price(owner_client, owner_user):
    zev = factories.ZevFactory(owner=owner_user)
    participant = factories.ParticipantFactory(zev=zev)
    other = factories.ParticipantFactory(zev=zev)
    for producer, kwh in ((participant, "1"), (other, "2")):
        meter = factories.assignment_for(producer, meter_type=MeteringPointType.PRODUCTION)
        add_reading(meter, direction=ReadingDirection.OUT, kwh=kwh)
    demand = add_reading(factories.assignment_for(other), kwh="3")
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, name="Feed-in", energy_type=EnergyType.FEED_IN, category=TariffCategory.ENERGY)
    # The sole consumer has no grid remainder or nonzero percentage base.
    dynamic_tariff(zev, make_source())
    factories.percentage_tariff(zev, energy_type=EnergyType.LOCAL, percentage="0")

    # The local sale also uses thirds, but the export pool is exactly zero.
    invoice = generate_invoice(participant, DAY, DAY + timedelta(days=1))
    assert invoice.total_local_sold_kwh == 1
    assert invoice.total_feed_in_kwh == 0
    assert invoice.local_sale_feed_in_chf is None
    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        response = submit_generation(owner_client, participant, "generate-all")
        assert response.status_code == 202, response.json()
        queue.assert_called_once()

    demand.energy_kwh = Decimal("2")
    demand.save(update_fields=["energy_kwh"])
    assert_price_gap_before_queueing(owner_client, participant, source)


def test_no_grid_price_for_zero_quantity_zero_weight_or_unassigned_readings(owner_client, owner_user):
    zev = factories.ZevFactory(owner=owner_user)
    participant = factories.ParticipantFactory(zev=zev, allocation_weight=Decimal("0"))
    shared = factories.MeteringPointAssignmentFactory(
        participant=participant, metering_point__zev=zev, allocation_mode=AllocationMode.COMMUNITY,
    )
    add_reading(shared)
    add_reading(factories.assignment_for(participant), kwh="0")
    # A correction in an unrelated assignment gap must never reach the split.
    gap = factories.assignment_for(participant, valid_from=DAY + timedelta(days=1))
    add_reading(gap, NOON + timedelta(hours=1), kwh="-1")
    add_reading(gap, NOON + timedelta(hours=2), kwh="1")
    dynamic_tariff(zev, make_source())

    assert generate_invoice(participant, DAY, DAY + timedelta(days=1)).total_grid_kwh == 0
    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        response = submit_generation(owner_client, participant, "generate-all")
    assert response.status_code == 202, response.json()
    queue.assert_called_once()


def test_half_hour_power_matches_preview_storage_and_invoice(owner_client, participant):
    meter = factories.assignment_for(participant).metering_point
    rows = [f"{meter.meter_id},{DAY} {i // 60:02d}:{i % 60:02d},{4 if i == 720 else 0}" for i in range(0, 1440, 30)]
    data = ("meter_id,timestamp,kW\n" + "\n".join(rows)).encode()
    fields = dict(zev_id=participant.zev_id, source_unit="average_kw", standard_interval_minutes=30, col_energy_kwh="2")
    preview = preview_csv(owner_client, "half.csv", data, **fields).data
    assert len(preview["samples"]) == 3
    assert preview["samples"][0]["energy_kwh"] == preview["total_kwh"]["in"] == "2.0000"
    log = upload_csv(owner_client, "half.csv", data, confirmation=preview["confirmation"], **fields).data
    assert log["rows_imported"] == 48
    assert meter.readings.get(timestamp=NOON).energy_kwh == Decimal("2")

    source = make_source()
    dynamic_tariff(participant.zev, source)
    for quarter in range(2):
        store(source, NOON + timedelta(minutes=15 * quarter), "0.20")
    assert submit_generation(owner_client, participant, "generate").status_code == 201
    invoice = participant.invoices.get()
    assert invoice.total_grid_kwh == Decimal("2")
    assert invoice.subtotal_chf == Decimal("0.40")
