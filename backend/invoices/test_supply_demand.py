"""Synthetic Swiss quarter hours. SPEC-2026-12-supply-demand-local §9."""
import io
from datetime import date, time, timedelta
from decimal import Decimal as D

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import VatRate
from audit.models import AuditEvent
from allocation.errors import AllocationError
from allocation.validity import business_tz, period_window
from feasibility.prefill import build_prefill
from mcp_server.tools.explain_invoice import _lines
from metering.models import MeterReading, QuarantinedReading
from metering.pool import MERGED, QUARTER, check_pool
from metering.testing import preview_csv, upload_csv
from tariffs.models import BillingMode, Tariff
from tariffs.test_fixed_share_api import ROOT, payload
from testing import factories
from testing.helpers import authenticate, clear_vat_rates
from zev.models import AllocationMode, VatMode, ZevAccessGrant, ZevAccessRole
from zev.test_transfer import export_and_clear
from zev.transfer.importer import import_archive

from .contract_pdf import _build_contract_context
from .engine import DynamicTariffError, generate_invoice, preflight_invoice_generation
from .local_evidence import InvalidEvidence, reconcile
from .models import Invoice, InvoiceStatus
from .pdf import TEMPLATE_NAME, _build_template_context as invoice_context, _render_template
from .pricing import SupplyDemandRate
from .readiness import compute_readiness
from .reading_impact import flag_deleted_slot_impacts
from .replay import consumption_replay
from .tariff_overview import _build_template_context
from .tariff_progression import build_progression
from .test_dynamic_pricing import dynamic_tariff, generation_errors, make_source, store
from .test_fixed_share import JAN, TS, inputs, meter, slot

pytestmark = pytest.mark.django_db
DAY = TS.date()
AUTUMN = date(2026, 10, 25)
MODE = BillingMode.SUPPLY_DEMAND


def starts(day):
    first, end = period_window(day, day)
    return [first + QUARTER * i for i in range((end - first) // QUARTER)]


def setup_pool(zev, *, day=DAY, mode=AllocationMode.PERSONAL, c=(1, 8), p=(3, 2), references=True):
    zev.invoice_language = "en"
    zev.save()
    if references:
        inputs(zev)
    local = factories.TariffFactory(zev=zev, billing_mode=MODE)
    buyer, seller = factories.ParticipantFactory.create_batch(2, zev=zev)
    points = []
    for production, person, values in ((False, buyer, c), (True, seller, p)):
        point = meter(person, production, [], mode)
        points.append(point)
        instants = starts(day)
        amounts = dict(zip(instants[48:], values))
        MeterReading.objects.bulk_create([
            MeterReading(metering_point=point, timestamp=ts, direction="out" if production else "in",
                         energy_kwh=D(amounts.get(ts, 0))) for ts in instants
        ])
    return buyer, seller, local, *points


def detail(invoice, day=DAY):
    return reconcile(invoice, invoice.items.all(), invoice.local_price_evidence.payload, day)


class TestSupplyDemand:
    @pytest.mark.parametrize("mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
    def test_lines(self, zev, mode):
        buyer, seller, *_ = setup_pool(zev, mode=mode)
        preflight_invoice_generation(zev, DAY, DAY)
        bills = [generate_invoice(person, DAY, DAY) for person in (buyer, seller)]
        rows = [row for bill in bills for row in detail(bill)]
        assert {D(r["local"]) for r in rows} == {D(".129"), D(".2368")}
        if mode == AllocationMode.PERSONAL:
            assert [bill.total_chf for bill in bills] == [D("2.26"), D("-.76")]
            for sign, bill in zip((1, -1), bills):
                item = bill.items.get(is_supply_demand=True)
                assert item.quantity_kwh == 3 and item.is_local_sale == (sign == -1)
                assert item.unit_price_chf == sign * D(".20087")
                assert item.total_chf == sign * D(".60")
                assert "kWh-weighted average" in item.description
        else:
            for bill in bills:
                assert bill.items.filter(is_supply_demand=True).count() == 2
                assert {r["direction"] for r in detail(bill)} == {"purchase", "sale"}

    @pytest.mark.parametrize("f,g,c,p,floor,cap,expected", [
        (".10", ".276", 1, 3, False, None, ".144"),
        (".30", ".20", 1, 3, False, None, ".225"), (".30", ".20", 8, 2, False, None, ".28"),
        (".30", ".20", 1, 3, False, 100, ".2"), (".30", ".20", 8, 2, False, 80, ".16"),
        ("-.08", "-.02", 1, 1, False, None, "-.05"), ("-.08", "-.02", 1, 1, True, None, "0"),
        ("-.08", "-.02", 1, 1, True, 80, "-.02"),
    ])
    def test_limits(self, f, g, c, p, floor, cap, expected):
        rate = SupplyDemandRate(None, D(f), D(g), floor, D(cap) if cap else None)
        assert rate.resolve(D(c), D(p)).price == D(expected)

    @pytest.mark.parametrize("mode,rate,price", [
        ("inclusive", ".081", ".189178"), ("inclusive", ".077", ".188626"),
        ("registered", ".081", ".178"), ("not_registered", ".081", ".178"),
    ])
    def test_vat(self, zev, mode, rate, price):
        clear_vat_rates()
        VatRate.objects.create(valid_from=JAN, rate=D(rate))
        zev.vat_mode = mode
        if mode == VatMode.REGISTERED:
            zev.vat_number = "CHE-123.456.789 MWST"
        buyer, seller, *_ = setup_pool(zev, c=(100,), p=(100,))
        buy, sell = [generate_invoice(person, DAY, DAY) for person in (buyer, seller)]
        clear_vat_rates()
        assert D(detail(buy)[0]["local"]) == D(detail(sell)[0]["local"]) == D(price)
        assert sell.vat_chf == 0
        assert (buy.vat_chf > 0) == (mode == VatMode.REGISTERED)

    def test_sources(self, zev):
        buyer, _, local, *_ = setup_pool(zev)
        local.include_feed_in_add_ons = True
        local.save()
        extra = factories.TariffFactory(zev=zev, energy_type="feed_in", feed_in_role="add_on")
        with pytest.raises(DynamicTariffError) as exc:
            preflight_invoice_generation(zev, DAY, DAY)
        assert exc.value.code == "fixed_share_add_on_missing"
        factories.TariffPeriodFactory(tariff=extra, price_chf_per_kwh=D(".02"))
        assert D(detail(generate_invoice(buyer, DAY, DAY))[0]["local"]) == D(".144")

    def test_pool(self, zev, owner_client):
        buyer, _, _, incoming, outgoing = setup_pool(zev)
        url = f"/api/v1/zev/metering-points/{outgoing.id}/operating-day/{DAY}/"
        first, end = period_window(DAY, DAY)
        outgoing.readings.filter(timestamp__lt=first + 56 * QUARTER).delete()
        with pytest.raises(DynamicTariffError) as exc:
            preflight_invoice_generation(zev, DAY, DAY)
        assert exc.value.code == "supply_demand_incomplete"
        assert exc.value.missing_at == first
        window = {"start": (first + 56 * QUARTER + timedelta(minutes=7)).isoformat(),
                  "end": end.isoformat(), "operator_ref": "PV 1"}
        response = owner_client.put(url, window, format="json")
        assert response.status_code == 200, response.data
        assert owner_client.head(url).status_code == 200
        assert owner_client.get(url).data["operator_ref"] == "PV 1"
        preflight_invoice_generation(zev, DAY, DAY)
        assert outgoing.readings.count() == 40
        bill = generate_invoice(buyer, DAY, DAY)
        assert AuditEvent.objects.filter(action_type="metering_point.operating_day").count() == 1
        assert owner_client.put(url, window, format="json").status_code == 200
        assert not bill.reading_impacts.exists()
        assert owner_client.delete(url).status_code == 204
        assert bill.reading_impacts.get().evidence["source"] == "operating-day"
        assert AuditEvent.objects.filter(action_type="metering_point.operating_day").count() == 2
        with pytest.raises(DynamicTariffError):
            generate_invoice(buyer, DAY, DAY, preview=True)
        incoming.readings.update(resolution="hourly")
        with pytest.raises(AllocationError):
            preflight_invoice_generation(zev, DAY, DAY)

    @pytest.mark.parametrize("day", [date(2026, 3, 29), AUTUMN])
    def test_replay(self, zev, participant_user, participant_client, day):
        buyer, _, local, _, _ = setup_pool(zev, day=day)
        buyer.user = participant_user
        buyer.save()
        month = consumption_replay(buyer, day, day)[day.replace(day=1)]
        before = month.price()
        more = month.price(100)
        assert more.trades[0].production == 4
        assert more.trades[0].rate.resolve(D(1), D(4)).price == D(".1192")
        assert month.price() == before
        # The personal endpoint refuses the entire range, even if earlier days
        # have a different mode and contain no readings.
        Tariff.objects.filter(pk=local.pk).update(valid_from=day)
        response = participant_client.get("/api/v1/metering/readings/savings/", {
            "zev_id": zev.pk, "participant_id": buyer.pk, "date_from": day - timedelta(days=1), "date_to": day,
            "grid_chf_per_kwh": ".30",
        })
        assert response.data == {"unavailable": "privacy"}

    def test_evidence(self, zev, admin_user):
        buyer, *_ = setup_pool(zev)
        bill = generate_invoice(buyer, DAY, DAY)
        rows = detail(bill)
        data = export_and_clear(zev, ["zev", "participants", "invoices"])
        restored = import_archive(io.BytesIO(data), owner=admin_user)
        bill = Invoice.objects.get(zev_id=restored["zev_id"])
        actual = detail(bill)
        assert actual[0]["item_id"] != rows[0]["item_id"]
        assert [r["amount_chf"] for r in actual] == [r["amount_chf"] for r in rows]
        bill.local_price_evidence.payload["lines"].clear()
        with pytest.raises(InvalidEvidence):
            detail(bill)

    def test_corrections(self, zev, owner_client):
        buyer, seller, _, incoming, _ = setup_pool(zev, c=(10,), p=(10,))
        generate_invoice(buyer, DAY, DAY)
        payout = generate_invoice(seller, DAY, DAY)
        Invoice.objects.filter(pk=payout.pk).update(status=InvoiceStatus.PAID)
        rows = incoming.readings.filter(timestamp=TS)
        assert flag_deleted_slot_impacts(zev=zev, readings=rows, batch_ids=[]) == 2
        rows.update(energy_kwh=30)
        result = owner_client.post(f"/api/v1/invoices/invoices/{payout.pk}/calculation-preview/")
        assert result.status_code == 200, result.data
        payout.refresh_from_db()
        assert payout.total_chf - D(result.data["total_chf"]) == D(".49")
        assert D(detail(payout)[0]["local"]) == D(".178")

    def test_detail(self, zev, owner_client, participant_client, participant_user):
        buyer, *_ = setup_pool(zev)
        bill = generate_invoice(buyer, DAY, DAY)
        url = f"/api/v1/invoices/invoices/{bill.pk}/local-price-detail/"
        assert owner_client.get(url).status_code == 400
        assert participant_client.get(url, {"date": DAY}).status_code == 404
        buyer.user = participant_user
        buyer.save()
        assert participant_client.get(url, {"date": DAY}).status_code == 404
        ZevAccessGrant.objects.create(zev=zev, user=participant_user, role=ZevAccessRole.VIEWER)
        authenticate(participant_client, participant_user)  # Changing access revokes the old session.
        assert participant_client.get(url, {"date": DAY}).status_code == 404
        denied = participant_client.get(f"/api/v1/zev/zevs/{zev.pk}/export/")
        assert denied.status_code == 403 and denied.json()["code"] == "omit_invoice_evidence"
        ordinary = owner_client.get(f"/api/v1/invoices/invoices/{bill.pk}/").data
        assert "local_price_evidence" not in ordinary and "slots" not in ordinary
        line = next(line for line in _lines(ordinary) if line["type"] == "local_energy")
        assert D(line["unit_price"]) == D(".20087")
        assert "kWh-weighted average" in line["description"]
        response = owner_client.get(url, {"date": DAY})
        assert response.data["rows"] == detail(bill)
        assert "no-store" in response["Cache-Control"]
        for invalid in ("not-a-date", "20260105", "2026-01-06"):
            assert owner_client.get(url, {"date": invalid}).status_code == 400
        type(zev).objects.filter(pk=zev.pk).update(disabled_at=timezone.now())
        assert owner_client.get(url, {"date": DAY}).status_code == 200
        assert participant_client.get(url, {"date": DAY}).status_code == 404
        bill.items.filter(is_supply_demand=True).update(total_chf=10)
        assert owner_client.get(url, {"date": DAY}).status_code == 409

    def test_writes(self, zev, owner_client):
        body = {**payload(zev), "billing_mode": MODE, "grid_price_cap_percent": "80"}
        def refused(response, code):
            assert response.status_code == 400
            assert code in {error["code"] for error in response.json()["validation_errors"]}

        refused(owner_client.post(ROOT, body, format="json"), "supply_demand_price")
        del body["producer_share_percent"]
        refused(owner_client.post(ROOT, {**body, "energy_type": "grid"}, format="json"), "supply_demand_local_only")
        response = owner_client.post(ROOT, body, format="json")
        assert response.status_code == 201, response.data
        assert response.data["fixed_share_summary"] is None
        url = f"{ROOT}{response.data['id']}/"
        refused(owner_client.patch(url, {"billing_mode": "energy"}, format="json"), "supply_demand_mode_change")
        with pytest.raises(ValidationError):
            factories.flat_tariff(zev)
        version = owner_client.post(url + "new-version/", {"valid_from": "2026-07-01"}, format="json")
        assert version.data["grid_price_cap_percent"] == "80.00"
        response = owner_client.patch(url, {"grid_price_cap_percent": None}, format="json")
        assert response.data["grid_price_cap_percent"] is None
        Tariff.objects.filter(zev=zev, billing_mode=MODE).delete()
        factories.flat_tariff(zev)
        assert owner_client.post(ROOT, body, format="json").status_code == 400

    def test_documents(self, zev):
        buyer, _, local, incoming, _ = setup_pool(zev, c=(".004",), p=(".012",))
        incoming.readings.filter(timestamp=TS).update(condition="56")
        bill = generate_invoice(buyer, DAY, DAY)
        item = bill.items.get(is_supply_demand=True)
        assert item.quantity_kwh == D(".0040") and item.total_chf == 0
        assert "Estimated readings" in item.description and detail(bill)[0]["estimated"]
        html = _render_template(TEMPLATE_NAME, invoice_context(bill))
        assert "C consumption, P production" in html
        assert "0.0040" in html and "0.12900" in html
        assert "0.000516" not in html and "Estimated readings" in html
        for cap in (None, D(80)):
            local.grid_price_cap_percent = cap
            local.save()
            expected = "80.00\u00a0%" if cap else "no cap"
            contract = _build_contract_context(buyer, as_of=DAY)
            assert expected in contract["tariff_rule"] and expected in contract["tr"]["info_tariff_text"]
            assert "agreed estimates" in contract["tr"]["metering_text"]
            overview = _build_template_context(zev, DAY, "valid")
            labels = [
                row["label"]
                for group in overview["groups"]
                for tariff_row in group["tariffs"]
                for row in tariff_row["price_rows"]
            ]
            assert any(expected in label for label in labels)

    def test_unavailable(self, zev):
        setup_pool(zev)
        factories.flat_tariff(zev, category="levies")
        assert slot(zev) is None
        history = build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", date_from=DAY, date_to=DAY)
        interval = history["intervals"][0]
        assert not interval["slots"] and interval["incomplete"][0]["reason"] == "requires_allocation"
        from tariffs.advisory import _day_prices
        quote, status = _day_prices(zev, DAY, None, [])
        assert status == "requires_allocation" and quote["local_rp"] is None
        result = build_prefill(zev)
        assert result.internal_price_requires_input and result.internal_energy_price_chf_per_kwh is None


@pytest.mark.parametrize("position", ["start", "end"])
def test_single_autumn_hour(zev, owner_client, position):
    point = factories.MeteringPointFactory(zev=zev)
    delta = QUARTER if position == "end" else timedelta()
    labels = dict.fromkeys((ts + delta).astimezone(business_tz()).strftime("%Y-%m-%d %H:%M") for ts in starts(AUTUMN))
    def portal_value(i, stamp):
        # The source register is 10 kWh. Exercise half-up on each split.
        if " 02:" in stamp:
            return "0.2001"
        return "0.0996" if i == 0 else "0.1"

    header = "meter_id,timestamp,energy_kwh,direction\n"
    content = (header + "".join(
        f"{point.meter_id},{stamp},{portal_value(i, stamp)},in\n" for i, stamp in enumerate(labels)
    )).encode()
    args = {"zev_id": str(zev.pk), "timestamp_position": position}
    preview = preview_csv(owner_client, "hour.csv", content, **args)
    assert preview.data["autumn_hour_once"]
    if position == "end":
        hint = preview_csv(owner_client, "hour.csv", content, zev_id=str(zev.pk))
        assert hint.data["suggested_timestamp_position"] == "end"
    split = dict(**args, autumn_hour="merged")
    token = preview_csv(owner_client, "hour.csv", content, **split).data["confirmation"]
    response = upload_csv(owner_client, "hour.csv", content, **split, confirmation=token)
    assert upload_csv(owner_client, "hour.csv", content, **split, confirmation=token).status_code == 200
    assert response.status_code == 201, response.data
    assert point.readings.count() == 100
    merged = point.readings.filter(estimate_ref=MERGED).order_by("timestamp")
    assert list(merged.values_list("energy_kwh", flat=True)) == [D(".1001")] * 4 + [D(".1000")] * 4
    assert merged.first().timestamp == starts(AUTUMN)[7 if position == "end" else 8]
    batch = merged.first().import_batch
    identical = upload_csv(owner_client, "hour.csv", content, **split, overwrite_existing="true")
    assert identical.status_code == 201
    assert merged.filter(import_batch=batch).count() == 8
    changed = content.replace(b"0.2001", b"0.2003", 1)
    assert upload_csv(owner_client, "hour.csv", changed, **split, overwrite_existing="true").status_code == 201
    assert not merged.filter(import_batch=batch).exists()
    assert len(set(merged.values_list("import_batch", flat=True))) == 1
    assert upload_csv(owner_client, "hour.csv", content, **split, overwrite_existing="true").status_code == 201
    assert upload_csv(owner_client, "hour.csv", content, **args, overwrite_existing="true").status_code == 400
    duplicate = upload_csv(owner_client, "hour.csv", content, **args, autumn_hour="merged")
    assert duplicate.status_code == 400 and duplicate.json()["code"] == "csv_autumn_overwrite"
    assert sum(point.readings.values_list("energy_kwh", flat=True)) == 10
    measured = (header + "".join(
        f"{point.meter_id},{(ts + delta).isoformat()},0.1,in\n" for ts in starts(AUTUMN)
    )).encode()
    complete = preview_csv(owner_client, "actual.csv", measured, **args, autumn_hour="merged")
    assert complete.status_code == 400 and complete.json()["code"] == "csv_autumn_series"
    result = upload_csv(owner_client, "actual.csv", measured, **args, overwrite_existing="true")
    assert result.status_code == 201, result.data
    assert not merged.exists()
    assert sum(point.readings.values_list("energy_kwh", flat=True)) == 10


def test_agreed_estimate(zev, owner_client):
    buyer, _, _, incoming, _ = setup_pool(zev)
    incoming.readings.filter(timestamp=TS).delete()
    readiness = compute_readiness(zev, DAY, DAY)
    step = next(s for s in readiness["steps"] if s["key"] == "metering")
    assert step["detail_data"]["supply_gaps"][0]["meter_id"] == incoming.meter_id
    result = owner_client.get("/api/v1/metering/readings/missing-slots-csv/", {
        "zev_id": zev.pk, "date_from": DAY, "date_to": DAY,
    })
    args = {"zev_id": str(zev.pk), "estimate_ref": "Register 1"}
    assert result.status_code == 200
    raw = b"".join(result.streaming_content)
    assert preview_csv(owner_client, "gap.csv", raw, **args).status_code == 400
    filled = raw.replace(b",in,\r", b",in,0.25\r")
    held = QuarantinedReading.objects.create(metering_point=incoming, timestamp=TS, energy_kwh=".25")
    blocked = upload_csv(owner_client, "gap.csv", filled, **args)
    assert blocked.status_code == 400 and blocked.json()["code"] == "csv_estimate_slot"
    held.delete()
    reserved = preview_csv(owner_client, "gap.csv", filled, zev_id=str(zev.pk), estimate_ref=MERGED)
    assert reserved.status_code == 400 and reserved.json()["code"] == "csv_estimate_reference"
    for options in ({"timestamp_position": "end"}, {"standard_interval_minutes": 60}):
        refused = preview_csv(owner_client, "gap.csv", filled, **args, **options)
        assert refused.status_code == 400 and refused.json()["code"] == "csv_estimate_format"
    invalid = filled + b"unknown,2026-01-02T00:00:00+01:00,in,1.0\n"
    assert preview_csv(owner_client, "gap.csv", invalid, **args).status_code == 400
    token = preview_csv(owner_client, "gap.csv", filled, **args).data["confirmation"]
    response = upload_csv(owner_client, "gap.csv", filled, **args, confirmation=token)
    retry = upload_csv(owner_client, "gap.csv", filled, **args, confirmation=token)
    assert retry.status_code == 200 and retry.data["id"] == response.data["id"]
    assert response.status_code == 201, response.data
    bill = generate_invoice(buyer, DAY, DAY)
    assert detail(bill)[0]["estimated"]
    assert preview_csv(owner_client, "gap.csv", filled, **args).status_code == 400
    measured = upload_csv(owner_client, "measured.csv", filled, zev_id=str(zev.pk), overwrite_existing="true",
                          standard_interval_minutes=15)
    assert measured.status_code == 201, measured.data
    assert not incoming.readings.get(timestamp=TS).estimate_ref
    assert bill.reading_impacts.exists()
    assert detail(bill)[0]["estimated"]


def test_band_fallback_and_zero_percent_feed_in(zev):
    buyer, *_ = setup_pool(zev, references=False)
    grid = factories.flat_tariff(zev, energy_type="grid", price=".276")
    feed = factories.percentage_tariff(zev, energy_type="feed_in", percentage="0")
    for tariff in (grid, feed):
        tariff.periods.update(period_type="high", time_from=time(8), time_to=time(9))
    assert D(detail(generate_invoice(buyer, DAY, DAY))[0]["local"]) == D(".069")


def test_intra_slot_price_change_and_unused_gaps(zev):
    buyer, *_ = setup_pool(zev, references=False, c=(1,), p=(1,))
    source = make_source()
    dynamic_tariff(zev, source, category="energy")
    factories.flat_tariff(zev, energy_type="feed_in", price=".08")
    store(source, TS, ".2", minutes=5)
    store(source, TS + timedelta(minutes=5), ".4", minutes=10)
    with pytest.raises(DynamicTariffError) as exc:
        preflight_invoice_generation(zev, DAY, DAY)
    assert exc.value.code == "dynamic_reading_price_change"
    first, end = period_window(DAY, DAY)
    if first < TS:
        store(source, first, ".2", minutes=int((TS - first).total_seconds() // 60))
    store(source, TS + QUARTER, ".2", minutes=int((end - TS - QUARTER).total_seconds() // 60))

    def tariff_step():
        return next(s for s in compute_readiness(zev, DAY, DAY)["steps"] if s["key"] == "tariffs")

    assert "dynamic_reading_price_change" in tariff_step()["detail_data"]["price_issues"]
    from tariffs.dynamic.models import DynamicPricePoint
    DynamicPricePoint.objects.filter(source=source).update(price_chf_per_kwh=D(".2"))
    assert tariff_step()["status"] == "ok"
    DynamicPricePoint.objects.filter(source=source, valid_from__gte=TS + QUARTER).delete()
    assert D(detail(generate_invoice(buyer, DAY, DAY))[0]["local"]) == D(".14")
    step = next(s for s in compute_readiness(zev, DAY, DAY)["steps"] if s["key"] == "tariffs")
    assert "dynamic_price_gap" in step["detail_data"]["price_issues"]


@pytest.mark.parametrize("problem", ["resolution", "alignment", "incomplete"])
def test_worker_preflight_and_preview_agree(zev, admin_client, problem):
    buyer, _, _, point, producer = setup_pool(zev)
    end = DAY + timedelta(days=1)
    MeterReading.objects.bulk_create([
        MeterReading(metering_point=mp, timestamp=ts, energy_kwh=0, direction=direction)
        for mp, direction in ((point, "in"), (producer, "out")) for ts in starts(end)
    ])
    if problem == "resolution":
        MeterReading.objects.filter(metering_point__zev=zev).update(resolution="hourly")
    elif problem == "alignment":
        point.readings.filter(timestamp=TS).update(timestamp=TS + timedelta(minutes=1))
    else:
        spare = factories.MeteringPointFactory(zev=zev, meter_type="bidirectional")
        MeterReading.objects.bulk_create([
            MeterReading(metering_point=spare, timestamp=ts, energy_kwh=0, direction="in") for ts in starts(DAY)
        ])
    for failure in generation_errors(admin_client, buyer, (DAY, end)):
        assert failure["code"] == "supply_demand_" + problem
        assert failure["tariff_id"] and failure["tariff_name"] and failure["missing_at"]
    for run in (lambda: preflight_invoice_generation(zev, DAY, end),
                lambda: generate_invoice(buyer, DAY, end, preview=True),
                lambda: generate_invoice(buyer, DAY, end)):
        with pytest.raises(DynamicTariffError) as exc:
            run()
        assert exc.value.code == "supply_demand_" + problem
    assert not buyer.invoices.exists()


def test_unassigned_production_changes_both_sides_and_frozen_dates(zev):
    buyer, seller, local, _, _ = setup_pool(zev, c=(1,), p=(1,))
    spare = factories.MeteringPointFactory(zev=zev, meter_type="production", is_active=False)
    MeterReading.objects.bulk_create([
        MeterReading(metering_point=spare, timestamp=ts, direction="out", energy_kwh=0) for ts in starts(DAY)
    ])
    bills = [generate_invoice(p, DAY, DAY) for p in (buyer, seller)]
    spare.readings.filter(timestamp=TS).update(energy_kwh=2)
    charge, credit = [generate_invoice(p, DAY, DAY, preview=True) for p in (buyer, seller)]
    assert charge.total_chf == D(".13")
    assert credit.total_local_sold_kwh == D(".3333") and credit.local_sale_chf == D(".04")
    from .serializers import InvoiceItemSerializer
    corrected = generate_invoice(seller, DAY, DAY)
    item = corrected.items.get(is_supply_demand=True)
    assert _lines({"items": [InvoiceItemSerializer(item).data]})[0]["quantity"] == .3333
    bills[1] = corrected
    local.delete()
    type(buyer).objects.filter(pk=buyer.pk).update(valid_to=DAY - timedelta(days=1))
    assert flag_deleted_slot_impacts(zev=zev, readings=spare.readings.filter(timestamp=TS), batch_ids=[]) == 2
    assert all(bill.reading_impacts.exists() for bill in bills)


def test_zero_production_has_no_local_trade_until_simulation(zev, owner_client):
    buyer, _, _, _, outgoing = setup_pool(zev, references=False, p=())
    factories.flat_tariff(zev, energy_type="grid", price=".276")
    outgoing.readings.filter(timestamp=TS).update(condition="56")
    invoice = generate_invoice(buyer, DAY, DAY)
    assert invoice.has_estimated_readings
    assert "Estimated readings" not in invoice.items.get().description
    assert "Estimated readings" in _render_template(TEMPLATE_NAME, invoice_context(invoice))
    assert detail(invoice) == []
    assert not invoice.items.filter(is_supply_demand=True).exists()
    url = "/api/v1/metering/readings/managed-savings/"
    params = {"zev_id": zev.pk, "participant_id": buyer.pk, "date_from": DAY, "date_to": DAY,
              "extra_local_pct": 100, "grid_chf_per_kwh": ".30"}
    response = owner_client.get(url, params)
    assert response.status_code == 200, response.data
    assert response.data["months"][0]["scenarios"]["more_local"] is None
    factories.flat_tariff(zev, energy_type="feed_in", price=".08")
    replay = consumption_replay(buyer, DAY, DAY)[JAN]
    assert not replay.price().trades
    assert replay.price(100).trades[0].production == 1
    outgoing.readings.filter(timestamp=TS).delete()
    assert owner_client.get(url, params).data == {"unavailable": "allocation"}


def test_pool_is_bounded_and_removal_does_not_discard_readings(zev, django_assert_num_queries):
    _, _, local, _, point = setup_pool(zev)
    start, _ = period_window(DAY, DAY)
    point.operating_days.create(date=DAY, start=start, end=start + 56 * QUARTER, operator_ref="removal")
    days = {DAY + timedelta(days=i): local for i in range(31)}
    with django_assert_num_queries(4):
        result = check_pool(zev, days)
    assert result[DAY].problems["supply_demand_incomplete"][0] == start + 56 * QUARTER
    point.readings.filter(timestamp__gte=start + 56 * QUARTER).delete()
    assert not check_pool(zev, {DAY: local})[DAY].problems


def test_failed_replacement_preserves_evidence(zev, owner_client):
    buyer, _, _, _, outgoing = setup_pool(zev)
    invoice = generate_invoice(buyer, DAY, DAY)
    Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.APPROVED)
    previous = detail(invoice)
    outgoing.readings.filter(timestamp=TS).delete()
    response = owner_client.post(f"/api/v1/invoices/invoices/{invoice.pk}/replace/")
    assert response.status_code == 409, response.data
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.APPROVED and detail(invoice) == previous


@pytest.mark.parametrize("position", ["start", "end"])
def test_agreed_autumn_hour_across_both_channels(zev, owner_client, position):
    points = factories.MeteringPointFactory.create_batch(2, zev=zev, meter_type="bidirectional")
    delta = QUARTER if position == "end" else timedelta()
    labels = dict.fromkeys((ts + delta).astimezone(business_tz()).strftime("%Y-%m-%d %H:%M") for ts in starts(AUTUMN))
    body = ("meter_id,timestamp,energy_kwh,direction\n" + "".join(
        f"{point.meter_id},{stamp},0.1,{direction}\n"
        for point in points for direction in ("in", "out") for stamp in labels
    )).encode()
    args = {"zev_id": str(zev.pk)}
    response = upload_csv(owner_client, "portal.csv", body, **args, timestamp_position=position, autumn_hour="missing")
    assert response.status_code == 201, response.data
    result = owner_client.get("/api/v1/metering/readings/missing-slots-csv/", {
        **args, "date_from": AUTUMN, "date_to": AUTUMN,
    })
    csv = b"".join(result.streaming_content)
    assert len(csv.splitlines()) == 17
    first = b"02:45:00+02:00" if position == "end" else b"02:00:00+01:00"
    assert first in csv
    filled = csv.replace(b",\r\n", b",0.1\r\n")
    response = upload_csv(owner_client, "estimate.csv", filled, **args, estimate_ref="register 1")
    assert response.status_code == 201, response.data
    for point in points:
        assert point.readings.count() == 200
        assert point.readings.filter(estimate_ref="register 1").count() == 8
        assert sum(point.readings.values_list("energy_kwh", flat=True)) == 20


@pytest.mark.parametrize("position", ["start", "end"])
def test_signed_meter_changes_direction_between_folds(zev, owner_client, position):
    point = factories.MeteringPointFactory(zev=zev, meter_type="bidirectional")
    delta = QUARTER if position == "end" else timedelta()
    content = "meter_id,timestamp,energy_kwh\n"
    for ts in starts(AUTUMN):
        label = (ts + delta).astimezone(business_tz())
        content += f"{point.meter_id},{label:%Y-%m-%d %H:%M},{-1 if label.fold else 1}\n"
    args = {"zev_id": str(zev.pk), "timestamp_position": position}
    preview = preview_csv(owner_client, "signed.csv", content.encode(), **args)
    assert not preview.data.get("autumn_hour_once")
    assert preview_csv(owner_client, "signed.csv", content.encode(), **args, autumn_hour="merged").status_code == 400
    assert upload_csv(owner_client, "signed.csv", content.encode(), **args).status_code == 201
    assert point.readings.count() == 100
    assert point.readings.filter(direction="out").count() == 4
    assert not point.readings.exclude(estimate_ref="").exists()


def test_operating_day_protects_history_and_bounds_export(zev, owner_client, settings):
    point = factories.MeteringPointFactory(zev=zev)
    url = f"/api/v1/zev/metering-points/{point.id}/operating-day/"
    assert owner_client.get(url + DAY.strftime("%Y%m%d") + "/").status_code == 400
    start, end = period_window(DAY, DAY)
    point.operating_days.create(date=DAY, start=start, end=end, operator_ref="first day")
    assert point.has_reading_history()
    with pytest.raises(ValidationError):
        point.delete()
    point.meter_type = "bidirectional"
    with pytest.raises(ValidationError):
        point.save()
    params = {"zev_id": zev.pk, "date_from": DAY, "date_to": DAY}
    settings.IMPORT_MAX_ROWS = 2
    path = "/api/v1/metering/readings/missing-slots-csv/"
    response = owner_client.get(path, params, HTTP_ACCEPT="text/csv")
    assert response.status_code == 400 and response.data["code"] == "missing_slots_limit"
    settings.IMPORT_MAX_ROWS = 100
    response = owner_client.get(path, params, HTTP_ACCEPT="text/csv")
    assert response.status_code == 200 and len(b"".join(response.streaming_content).splitlines()) == 97


def test_manager_savings_honour_documented_connection(zev, owner_client):
    buyer, _, _, incoming, _ = setup_pool(zev)
    start, end = period_window(DAY, DAY)
    connected = start + 56 * QUARTER
    incoming.readings.filter(timestamp__lt=connected).delete()
    incoming.operating_days.create(date=DAY, start=connected, end=end, operator_ref="connection")
    response = owner_client.get("/api/v1/metering/readings/managed-savings/", {
        "zev_id": zev.pk, "participant_id": buyer.pk, "date_from": DAY, "date_to": DAY,
        "extra_local_pct": 100, "grid_chf_per_kwh": ".30",
    })
    assert response.status_code == 200
    assert not response.data["months"][0]["incomplete"]


def test_operating_times_and_gaps_require_management(zev, participant_client, participant_user):
    _, _, _, point, _ = setup_pool(zev)
    url = f"/api/v1/zev/metering-points/{point.pk}/operating-day/{DAY}/"
    path = "/api/v1/metering/readings/missing-slots-csv/"
    for viewer in (False, True):
        if viewer:
            ZevAccessGrant.objects.create(zev=zev, user=participant_user, role=ZevAccessRole.VIEWER)
            authenticate(participant_client, participant_user)
        assert participant_client.get(url).status_code in (403, 404)
        assert participant_client.put(url, {}, format="json").status_code in (403, 404)
        assert participant_client.delete(url).status_code in (403, 404)
        denied = participant_client.get(path, {"zev_id": zev.pk, "date_from": DAY, "date_to": DAY})
        assert denied.status_code in (400, 403, 404)
    assert not point.operating_days.exists()


def test_unimportable_archive_is_refused(zev, owner_client, monkeypatch):
    monkeypatch.setattr("zev.transfer.importer.MAX_TRANSFER_MEMBERS", 1)
    response = owner_client.get(f"/api/v1/zev/zevs/{zev.pk}/export/")
    assert response.status_code == 400 and response.json()["code"] == "archive_limit"


def test_multiple_gap_examples_and_omitted_count(zev):
    _, _, _, incoming, outgoing = setup_pool(zev)
    incoming.readings.all().delete()
    outgoing.readings.all().delete()
    readiness = compute_readiness(zev, DAY, DAY)
    data = next(s["detail_data"] for s in readiness["steps"] if s["key"] == "metering")
    assert {gap["meter_id"] for gap in data["supply_gaps"]} == {incoming.meter_id, outgoing.meter_id}
    assert data["more_supply_gaps"] == 2 * len(starts(DAY)) - 2
