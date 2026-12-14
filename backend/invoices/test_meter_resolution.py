from datetime import date, time, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from allocation.validity import period_window
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from metering.testing import detect_csv, upload_csv
from tariffs.models import EnergyType, PeriodType
from testing import factories
from zev.models import MeteringPointType

from .engine import generate_invoices_for_zev
from .models import Invoice, InvoiceStatus

pytestmark = pytest.mark.django_db

DAY = date(2026, 2, 1)
PERIOD = DAY, DAY + timedelta(days=1)


@pytest.fixture
def community():
    owner = factories.OwnerFactory()
    zev = factories.ZevFactory(owner=owner)
    consumer = factories.ParticipantFactory(zev=zev)
    producer = factories.ParticipantFactory(zev=zev)
    consumption_meter = factories.assignment_for(consumer).metering_point
    production_meter = factories.assignment_for(producer, meter_type=MeteringPointType.PRODUCTION).metering_point
    factories.flat_tariff(zev, energy_type=EnergyType.LOCAL, price="0.10")
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price="0.20")
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price="0.05")
    start, _ = period_window(*PERIOD)
    MeterReading.objects.create(metering_point=consumption_meter, timestamp=start, energy_kwh=Decimal("0.25"))
    client = APIClient()
    client.force_authenticate(owner)
    return client, consumer, production_meter


def _generate(client, consumer):
    return client.post("/api/v1/invoices/invoices/generate/", {
        "participant_id": consumer.pk, "period_start": PERIOD[0], "period_end": PERIOD[1],
    })


def _production_reading(meter, timestamp, resolution=ReadingResolution.HOURLY):
    return MeterReading.objects.create(
        metering_point=meter, timestamp=timestamp, direction=ReadingDirection.OUT,
        energy_kwh=Decimal("1"), resolution=resolution,
    )


def test_detected_hourly_profile_cannot_be_billed_with_quarter_hour_consumption(community):
    client, consumer, production_meter = community
    first = MeterReading.objects.get(metering_point__zev=consumer.zev)
    MeterReading.objects.bulk_create([
        MeterReading(metering_point=first.metering_point, timestamp=first.timestamp + timedelta(minutes=15 * i),
                     energy_kwh=first.energy_kwh)
        for i in range(1, 96)
    ])
    header = ["meter_id", "date", *(f"{hour:02d}:00" for hour in range(24)), "Summe"]
    row = [production_meter.meter_id, DAY.isoformat(), *(["1"] * 24), "24"]
    content = (";".join(header) + "\n" + ";".join(row) + "\n").encode()
    detection = detect_csv(client, "production.csv", content)
    assert detection.status_code == 200, detection.data
    settings = detection.data["settings"]
    columns = {f"col_{key}": value for key, value in settings["column_map"].items() if value is not None}
    response = upload_csv(
        client, "production.csv", content, zev_id=consumer.zev_id,
        **{key: value for key, value in settings.items() if key != "column_map"}, **columns,
    )
    assert response.status_code == 201, response.data
    assert response.data["rows_imported"] == 24
    response = _generate(client, consumer)
    assert response.status_code == 400, response.data
    assert "mixed reading resolutions (15min, hourly)" in response.data["error"].lower()
    assert not Invoice.objects.exists()
    assert set(production_meter.readings.values_list("resolution", flat=True)) == {ReadingResolution.HOURLY}


def test_mixed_resolutions_fail_generation_even_when_the_producer_has_no_assignment(community):
    client, consumer, production_meter = community
    production_meter.assignments.all().delete()
    start, _ = period_window(*PERIOD)
    _production_reading(production_meter, start)

    response = _generate(client, consumer)
    assert response.status_code == 400, response.data
    assert "mixed reading resolutions" in response.data["error"].lower()

    with patch("invoices.views.generate_zev_invoices_task.delay") as queue:
        response = client.post("/api/v1/invoices/invoices/generate-all/", {
            "zev_id": consumer.zev_id, "period_start": PERIOD[0], "period_end": PERIOD[1],
        })
    assert response.status_code == 400, response.data
    assert "mixed reading resolutions" in response.data["error"].lower()
    queue.assert_not_called()

    result = generate_invoices_for_zev(consumer.zev, *PERIOD)
    assert not result.invoices
    assert len(result.failures) == 2
    assert all("mixed reading resolutions" in failure["error"].lower() for failure in result.failures)
    assert not Invoice.objects.exists()


def test_mixed_resolution_blocks_preview_and_replace(community):
    client, consumer, production_meter = community
    original = factories.InvoiceFactory(
        zev=consumer.zev, participant=consumer, period_start=PERIOD[0], period_end=PERIOD[1],
        status=InvoiceStatus.APPROVED, total_chf=Decimal("4.80"),
    )
    start, _ = period_window(*PERIOD)
    _production_reading(production_meter, start)

    for action in ("calculation-preview", "replace"):
        response = client.post(f"/api/v1/invoices/invoices/{original.pk}/{action}/")
        assert response.status_code == 400, response.data
        assert "mixed reading resolutions" in response.data["error"].lower()

    original.refresh_from_db()
    assert original.status == InvoiceStatus.APPROVED
    assert original.total_chf == Decimal("4.80")
    assert Invoice.objects.count() == 1


def test_unrecognized_stored_resolution_blocks_generation(community):
    client, consumer, _production_meter = community
    MeterReading.objects.filter(metering_point__zev=consumer.zev).update(resolution="QH")

    response = _generate(client, consumer)
    assert response.status_code == 400, response.data
    assert "unsupported reading resolutions (qh)" in response.data["error"].lower()
    assert not Invoice.objects.exists()


@pytest.mark.parametrize("resolution", ReadingResolution.values)
def test_homogeneous_billing_ignores_readings_outside_the_pool(community, resolution):
    client, consumer, production_meter = community
    start, end = period_window(*PERIOD)
    consumption = MeterReading.objects.get(metering_point__zev=consumer.zev)
    consumption.energy_kwh = Decimal("1")
    consumption.resolution = resolution
    consumption.save(update_fields=["energy_kwh", "resolution"])
    _production_reading(production_meter, start, resolution)

    other_resolution = ReadingResolution.DAILY if resolution == ReadingResolution.HOURLY else ReadingResolution.HOURLY
    _production_reading(production_meter, start - timedelta(minutes=15), other_resolution)
    _production_reading(production_meter, end, other_resolution)
    _production_reading(consumption.metering_point, start, other_resolution)  # Wrong direction for its type.
    foreign_meter = factories.MeteringPointFactory(meter_type=MeteringPointType.PRODUCTION)
    _production_reading(foreign_meter, start, other_resolution)

    response = _generate(client, consumer)
    assert response.status_code == 201, response.data
    invoice = consumer.invoices.get()
    assert invoice.total_local_kwh == Decimal("1")
    assert invoice.total_grid_kwh == Decimal("0")


def test_daily_total_uses_the_static_band_at_swiss_midnight(community):
    client, consumer, _ = community
    grid = consumer.zev.tariffs.get(energy_type=EnergyType.GRID)
    grid.periods.update(period_type=PeriodType.LOW, time_from=time(0), time_to=time(6))
    factories.TariffPeriodFactory(
        tariff=grid, period_type=PeriodType.HIGH, time_from=time(6), time_to=time(0),
        price_chf_per_kwh=Decimal("0.40"),
    )
    MeterReading.objects.filter(metering_point__zev=consumer.zev).update(
        resolution=ReadingResolution.DAILY, energy_kwh=Decimal("4"),
    )

    response = _generate(client, consumer)
    assert response.status_code == 201, response.data
    invoice = consumer.invoices.get()
    assert invoice.total_grid_kwh == Decimal("4")
    assert invoice.subtotal_chf == Decimal("0.80")
