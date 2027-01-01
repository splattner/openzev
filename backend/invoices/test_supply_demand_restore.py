"""Large evidence payloads, scoped and whole-instance recovery."""
import io
import json
import zipfile
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

import pytest

from allocation.validity import period_window
from backups.test_archive import build
from backups.test_restore_instance import restore_from as restore_instance
from backups.test_restore_zev import restore_from as restore_zev
from metering.models import MeterOperatingDay, MeterReading
from testing import factories
from zev.test_transfer import export_and_clear, rewrite_archive
from zev.transfer import ArchiveError, ImportFailed
from zev.transfer.importer import MAX_TRANSFER_COMPRESSED_BYTES, MAX_TRANSFER_DECOMPRESSED_BYTES, import_archive

from .engine import generate_invoice
from .models import Invoice, InvoiceItem, InvoiceLocalPriceEvidence
from .test_supply_demand import DAY, TS, detail, setup_pool

pytestmark = pytest.mark.django_db


def create_monthly_bills(zev, people):
    tariff = str(uuid4())
    invoices, items, traces = [], [], []
    for month in range(1, 13):
        days = monthrange(2026, month)[1]
        start, end = date(2026, month, 1), date(2026, month, days)
        slots = []
        for day in range(1, days + 1):
            current = date(2026, month, day)
            first, _ = period_window(current, current)
            for i in range(32, 80):
                stamp = (first + timedelta(minutes=15 * i)).isoformat().replace("+00:00", "Z")
                slots.append([stamp, "21.0000", "21.0000", "0.08000", "0.27600", False])
        entries = [[0, i, "1.0000", None] for i in range(len(slots))]
        amount = (len(slots) * Decimal(".178")).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        for person in people:
            bill = Invoice(
                zev=zev, participant=person, invoice_number=f"INV-{len(invoices)+1:05}",
                period_start=start, period_end=end, total_local_kwh=len(slots), total_chf=amount, subtotal_chf=amount,
            )
            item = InvoiceItem(
                invoice=bill, item_type="local_energy", tariff_category="energy", description="Local purchase",
                quantity_kwh=len(slots), unit_price_chf=Decimal(".178"), total_chf=amount, is_supply_demand=True, is_local_sale=False,
            )
            invoices.append(bill)
            items.append(item)
            traces.append(InvoiceLocalPriceEvidence(invoice=bill, payload={
                "schema": 1, "vat_mode": "not_registered", "vat_date": end.isoformat(), "vat_fraction": "0",
                "versions": [[tariff, start.isoformat(), end.isoformat(), False, False, None]],
                "lines": [[str(item.pk), 0, "default"]], "slots": slots, "entries": entries,
            }))
    Invoice.objects.bulk_create(invoices)
    InvoiceItem.objects.bulk_create(items)
    InvoiceLocalPriceEvidence.objects.bulk_create(traces, batch_size=12)


def test_year_without_tariffs(zev, admin_user):
    create_monthly_bills(zev, factories.ParticipantFactory.create_batch(21, zev=zev))
    raw = export_and_clear(zev, ["zev", "participants", "invoices"])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert len(raw) <= MAX_TRANSFER_COMPRESSED_BYTES
        assert sum(entry.file_size for entry in archive.infolist()) <= MAX_TRANSFER_DECOMPRESSED_BYTES
    # The importer replays every line of all 252 invoices before committing.
    result = import_archive(io.BytesIO(raw), owner=admin_user)
    restored = InvoiceLocalPriceEvidence.objects.filter(invoice__zev_id=result["zev_id"])
    assert restored.count() == 252
    assert sum(len(payload["entries"]) for payload in restored.values_list("payload", flat=True).iterator(
        chunk_size=12,
    )) == 21 * 365 * 48


@pytest.mark.parametrize("scope", ["instance", "zev"])
def test_restore_and_replay(zev, scope):
    buyer, _, _, point, _ = setup_pool(zev)
    first, end = period_window(DAY, DAY)
    window = MeterOperatingDay.objects.create(
        metering_point=point, date=DAY, start=first, end=end, operator_ref="operator record",
    )
    point.readings.filter(timestamp=TS).update(estimate_ref="agreed")
    bill = generate_invoice(buyer, DAY, DAY)
    expected = detail(bill)
    raw, _ = build(scope=scope, zev=zev if scope == "zev" else None)
    InvoiceLocalPriceEvidence.objects.filter(invoice=bill).delete()
    MeterOperatingDay.objects.filter(pk=window.pk).delete()
    point.readings.filter(timestamp=TS).update(estimate_ref="")
    if scope == "zev":
        restore_zev(raw, zev.pk, force=True)
    else:
        restore_instance(raw, force=True)
    assert detail(Invoice.objects.get(pk=bill.pk)) == expected
    assert point.readings.get(timestamp=TS).estimate_ref == "agreed"
    assert MeterOperatingDay.objects.get(pk=window.pk).operator_ref == "operator record"


@pytest.mark.parametrize("bad", ["missing", "foreign", "orphan", "nonfinite", "direction"])
def test_invalid_transfer_rolls_back_even_without_tariffs(zev, admin_user, bad):
    buyer, *_ = setup_pool(zev)
    generate_invoice(buyer, DAY, DAY)
    raw = export_and_clear(zev, ["zev", "participants", "invoices"])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        row, = json.loads(archive.read("invoices.json"))
    payload = row["local_price_evidence"]
    if bad == "missing":
        del row["local_price_evidence"]
    elif bad == "foreign":
        payload["lines"][0][0] = str(uuid4())
    elif bad == "orphan":
        payload["entries"].pop()
    elif bad == "nonfinite":
        payload["slots"][0][3] = "NaN"
    else:
        payload["lines"][0][2] = "producer_credit"
    changed = rewrite_archive(raw, replace={"invoices.json": [row]})
    before = type(zev).objects.count()
    with pytest.raises(ImportFailed):
        import_archive(io.BytesIO(changed), owner=admin_user)
    assert type(zev).objects.count() == before


@pytest.mark.parametrize("suffix", [b",]", b"] []", b"", b",{}"])
def test_malformed_invoice_tail_rolls_back(zev, admin_user, suffix):
    buyer, *_ = setup_pool(zev)
    generate_invoice(buyer, DAY, DAY)
    raw = export_and_clear(zev, ["zev", "participants", "invoices"])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        member = archive.read("invoices.json")
    assert member.endswith(b"]")
    changed = rewrite_archive(raw, replace={"invoices.json": member[:-1] + suffix})
    before = type(zev).objects.count()
    with pytest.raises(ArchiveError):
        import_archive(io.BytesIO(changed), owner=admin_user)
    assert type(zev).objects.count() == before


def test_operating_day_and_separate_approved_batch(zev, admin_user):
    _, _, _, point, _ = setup_pool(zev)
    start, end = period_window(DAY, DAY)
    start += timedelta(microseconds=123456)
    point.operating_days.create(date=DAY, start=start, end=end, operator_ref="record")
    point.readings.filter(timestamp=TS).update(import_source="csv", estimate_ref="approval")
    raw = export_and_clear(zev, ["zev", "participants", "metering_points", "readings"])
    result = import_archive(io.BytesIO(raw), owner=admin_user)
    restored = MeterReading.objects.filter(metering_point__zev_id=result["zev_id"])
    estimate = restored.get(estimate_ref="approval")
    window = estimate.metering_point.operating_days.get()
    assert window.operator_ref == "record" and window.start == start
    assert restored.filter(import_batch=estimate.import_batch).count() == 1
