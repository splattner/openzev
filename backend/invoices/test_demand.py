"""Public tariff and invoice paths with a synthetic operator bill and Swiss meter days."""

import io
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from billiard.exceptions import SoftTimeLimitExceeded
from rest_framework.test import APIClient

from accounts.models import VatRate
from allocation.validity import business_tz, period_window
from invoices.contract_pdf import _build_contract_context
from invoices.ancillary_costs import _invoice_amounts
from invoices.demand import _grid_energy, apportion
from invoices.engine import DynamicTariffError, generate_invoice, generate_invoices_for_zev, preflight_invoice_generation
from invoices.models import Invoice, InvoiceItem, InvoiceStatus
from invoices.readiness import compute_readiness
from invoices.reading_impact import affected_participant_days
from invoices.workflow import InvoiceApprovalError, approve_invoice, cancel_invoice
from metering.models import MeterReading
from tariffs.demand import QUARTER, connection_peak, month_end
from tariffs.importers.vse_json import parse_document
from tariffs.models import Tariff
from tariffs.test_vse_import import document, entry
from testing import factories
from testing.openapi import validate_json_response
from zev.models import AllocationMode, VatMode, ZevAccessGrant, ZevAccessRole
from zev.test_transfer import export_and_clear
from zev.transfer import ImportFailed, import_archive

ROOT = "/api/v1/tariffs/tariffs/"
IMPORT = "/api/v1/tariffs/imports/vse/"
JAN = date(2026, 1, 1)
END = month_end(JAN)
TERMS = {
    "month": "2026-01-01", "reference": "Grid 01", "connection": "C", "minimum_kw": "30",
    "net_chf": "210", "peak_kw": "18", "peak_at": "2026-01-08T08:00+01:00",
}
POWER = {"months": [], "weekdays": [], "from": "00:00", "to": "00:00", "price": 7, "priceUnit": "CHF/kW/M"}
pytestmark = pytest.mark.django_db


def tariff(zev):
    return {
        "zev": str(zev.pk), "name": "Connection", "category": "grid_fees", "billing_mode": "demand",
        "valid_from": JAN.isoformat(), "price_chf_per_kw": "7",
    }


def quarter_hours(month):
    start, end = period_window(month, month_end(month))
    return [start + i * QUARTER for i in range((end - start) // QUARTER)]


@pytest.mark.parametrize("month,slots", [(3, 92), (10, 100)])
def test_quarters_and_offset_changes(month, slots):
    first = date(2026, month, 1)
    times = quarter_hours(first)
    assert len(times) == 30 * 96 + slots
    rows = [f"C,{ts.astimezone(business_tz()).isoformat()},1,measured" for ts in times]
    header = "connection,start,kwh,quality\n"
    assert connection_peak(first, "C", header + "\n".join(rows)) == (4, times[0], 0)
    rows[:4] = [f"C,{ts.isoformat()},{4 if i == 0 else 0},substitute" for i, ts in enumerate(times[:4])]
    assert connection_peak(first, "C", header + "\n".join(rows)) == (16, times[0], 4)
    for invalid in (
        rows[1:], rows + [rows[0]], rows[::2], rows[::4], rows[::96],
        [rows[0].replace("C,", "D,"), *rows[1:]], [rows[0].replace("substitute", "temporary"), *rows[1:]],
    ):
        with pytest.raises(ValueError):
            connection_peak(first, "C", header + "\n".join(invalid))


@pytest.mark.parametrize("power", [
    [{**POWER, "priceUnit": "CHF/kW"}], [{**POWER, "priceUnit": "CHF/kW/Y"}],
    [{**POWER, "from": "07:00"}], [{**POWER, "weekdays": ["Mo"]}], [{**POWER, "months": ["Jan"]}],
    [{**POWER, "price": "-1"}], [{**POWER, "price": "7.000001"}], [POWER, {**POWER, "price": 0}],
    [{"price": 7}], [None], "invalid",
])
def test_bad_power_keeps_valid_energy(power):
    raw = entry()
    raw["prices"]["power"] = power
    demand, energy = parse_document(document(raw)).candidates
    assert not demand.is_importable and demand.published_power
    assert energy.is_importable and energy.periods


def test_vse_stages_only_and_refuses_fee_override(zev, owner_client):
    payload = document(entry(standardBasegroup=True, prices={"power": [POWER]}))
    source = {"zev": str(zev.pk), "url": "https://operator.example/tariffs.json"}
    with patch("tariffs.views_import.fetch_tariff_document", return_value=(payload, "a" * 64)):
        preview = owner_client.post(IMPORT + "preview/", source, format="json")
        assert preview.status_code == 200
        row, = preview.data["candidates"]
        assert row["price_chf_per_kw"] == "7.00000" and not row["recommended"]
        data = {**source, "document_digest": "a" * 64, "selections": [{"key": row["key"], "billing_mode": "monthly_fee"}]}
        owner_client.post(IMPORT + "apply/", data, format="json")
        assert not zev.tariffs.exists()
        data["selections"] = [{"key": row["key"]}]
        for _ in range(2):
            owner_client.post(IMPORT + "apply/", data, format="json")
        saved = zev.tariffs.get()
        assert saved.published_power == [POWER] and not saved.demand_months
        assert saved.fixed_price_chf is None and saved.source_component == "power"


@pytest.mark.parametrize("extra", [
    {"category": "energy"}, {"energy_type": "grid"}, {"fixed_price_chf": "7"},
    {"price_chf_per_kw": "0"}, {"valid_from": "2026-01-02"}, {"valid_to": "2026-01-30"},
    {"split_key": "weight"}, {"demand_months": {"x": {}}}, {"price_chf_per_kw": "0.000001"},
])
def test_incompatible_tariff(zev, owner_client, extra):
    response = owner_client.post(ROOT, {**tariff(zev), **extra}, format="json")
    assert response.status_code == 400
    assert not zev.tariffs.exists()


@pytest.fixture
def endpoint(zev, owner_client):
    created = owner_client.post(ROOT, tariff(zev), format="json")
    assert created.status_code == 201, created.data
    validate_json_response(created)
    return ROOT + created.data["id"] + "/demand/"


def meter(zev, user, kwh="1", mode=AllocationMode.PERSONAL, *, production=False):
    point = factories.MeteringPointFactory(zev=zev, meter_type="production" if production else "consumption")
    factories.MeteringPointAssignmentFactory(
        metering_point=point, participant=user, valid_from=JAN, allocation_mode=mode,
    )
    MeterReading.objects.bulk_create([
        MeterReading(metering_point=point, timestamp=ts, resolution="hourly", energy_kwh=Decimal(kwh),
                     direction="out" if production else "in")
        for ts in quarter_hours(JAN)[::4]
    ])
    return point


def post(client, endpoint, op, **params):
    return client.post(endpoint, {**TERMS, "operation": op, **params}, format="json")


def test_manager_only_and_no_client_allocations(zev, endpoint, owner_client, participant_client):
    assert post(participant_client, endpoint, "preview").status_code in (403, 404)
    account = factories.OwnerFactory()
    ZevAccessGrant.objects.create(zev=zev, user=account, role=ZevAccessRole.VIEWER, valid_from=JAN)
    viewer = APIClient()
    viewer.force_authenticate(account)
    assert viewer.get(endpoint.removesuffix("demand/")).status_code == 200
    assert post(viewer, endpoint, "preview").status_code == 403
    other = Tariff.objects.create(**{**tariff(zev), "zev": factories.ZevFactory()})
    assert post(owner_client, ROOT + str(other.pk) + "/demand/", "preview").status_code in (403, 404)
    for extra in ({"minimum_kw": None}, {"net_chf": "126"}, {"shares": []}, {"peak_at": "2026-01-08T08:00"},
                  {"month": "2026-01-02"}, {"peak_at": "2026-02-01T00:00+01:00"}, {"peak_at": "2026-01-02T08:01Z"}):
        assert post(owner_client, endpoint, "preview", **extra).status_code == 400
    assert post(owner_client, endpoint, "confirm", digest="a" * 64, verified=False).status_code == 400
    assert not zev.tariffs.get().demand_months


def test_confirm_reconcile_and_correct(zev, endpoint, owner_client):
    a, b, empty = factories.ParticipantFactory.create_batch(3, zev=zev)
    point = meter(zev, a)
    meter(zev, b, "2")
    with pytest.raises(DynamicTariffError) as blocked:
        preflight_invoice_generation(zev, JAN, END)
    assert blocked.value.code == "demand_pending"
    step = next(row for row in compute_readiness(zev, JAN, END)["steps"] if row["key"] == "tariffs")
    assert step["detail_data"]["price_issues"] == ["demand_pending"]
    preview = post(owner_client, endpoint, "preview")
    assert preview.status_code == 200, preview.data
    validate_json_response(preview, path=ROOT + "{id}/demand/")
    assert preview.data["total_chf"] == "210.00"
    assert sorted(Decimal(row["amount_chf"]) for row in preview.data["shares"]) == [70, 140]
    assert not zev.tariffs.get().demand_months
    assert post(owner_client, endpoint, "confirm", digest="a" * 64, verified=True).status_code == 400
    saved = post(owner_client, endpoint, "confirm", digest=preview.data["digest"], verified=True)
    assert saved.status_code == 200, saved.data
    assert saved.data["confirmed"]
    assert owner_client.get(endpoint.removesuffix("demand/")).data["demand_rate_locked"]
    with pytest.raises(DynamicTariffError):
        generate_invoice(a, JAN, END - timedelta(days=1))
    assert generate_invoice(a, JAN, END, preview=True).total_chf == 70
    first = generate_invoice(a, JAN, END)
    assert first.items.get().demand_evidence["peak_at"] == TERMS["peak_at"].replace("+01:00", ":00+01:00")
    assert generate_invoice(a, JAN, END).subtotal_chf == 70
    assert generate_invoice(b, JAN, END).subtotal_chf == 140
    assert not generate_invoice(empty, JAN, END).items.exists()
    assert InvoiceItem.objects.filter(item_type="demand").count() == 2
    MeterReading.objects.filter(metering_point=point).update(energy_kwh=2)
    with pytest.raises(DynamicTariffError) as changed:
        generate_invoice(a, JAN, END)
    assert changed.value.code == "demand_changed"
    with pytest.raises(InvoiceApprovalError) as error:
        approve_invoice(InvoiceItem.objects.get(invoice__participant=a).invoice)
    assert error.value.details["code"] == "demand_changed"
    digest = post(owner_client, endpoint, "preview").data["digest"]
    assert post(owner_client, endpoint, "confirm", digest=digest, verified=True).status_code == 400
    assert owner_client.delete(endpoint.removesuffix("demand/")).status_code == 400
    assert sum(item.total_chf for item in InvoiceItem.objects.all()) == 210
    previous = saved.data["digest"]
    revised = post(owner_client, endpoint, "confirm", digest=digest, previous_digest=previous, verified=True)
    assert revised.status_code == 200, revised.data
    assert len(revised.data["conflicts"]) == 2
    with pytest.raises(InvoiceApprovalError) as error:
        approve_invoice(InvoiceItem.objects.get(invoice__participant=a).invoice)
    assert error.value.details["code"] == "demand_regenerate"
    assert generate_invoice(a, JAN, END).subtotal_chf == 105
    invoice = generate_invoice(b, JAN, END)
    amounts, warnings = _invoice_amounts(invoice)
    assert not warnings and amounts["grid"] == 105 and amounts["unclassified"] == 0
    assert sum(item.total_chf for item in InvoiceItem.objects.all()) == 210


def test_weighted_month_with_move_and_zero_basis(zev, endpoint, owner_client):
    a = factories.ParticipantFactory(zev=zev, allocation_weight=1)
    factories.ParticipantFactory(zev=zev, allocation_weight=2, valid_from=date(2026, 1, 17))
    point = meter(zev, a, "0", AllocationMode.COMMUNITY)
    assert post(owner_client, endpoint, "preview").status_code == 400
    point.readings.update(energy_kwh=1)
    result = post(owner_client, endpoint, "preview", minimum_kw="0", net_chf="126")
    assert result.status_code == 200, result.data
    assert sorted(Decimal(row["grid_kwh"]) for row in result.data["shares"]) == [240, 504]
    point.readings.first().delete()
    assert post(owner_client, endpoint, "preview").status_code == 400


def test_centimes_are_conserved_with_tied_remainders():
    assert apportion(Decimal("0.05"), {3: 1, 1: 1, 2: 1, 4: 0}) == {
        1: Decimal("0.02"), 2: Decimal("0.02"), 3: Decimal("0.01"),
    }


def confirm(client, endpoint, **terms):
    preview = post(client, endpoint, "preview", **terms)
    assert preview.status_code == 200, preview.data
    if "previous_digest" in preview.data:
        terms["previous_digest"] = preview.data["previous_digest"]
    result = post(client, endpoint, "confirm", digest=preview.data["digest"], verified=True, **terms)
    assert result.status_code == 200, result.data
    return result.data


@pytest.mark.parametrize("mode", [VatMode.INCLUSIVE, VatMode.REGISTERED])
def test_single_community_price_and_vat(zev, owner_client, endpoint, mode):
    from testing.helpers import clear_vat_rates

    clear_vat_rates()
    VatRate.objects.create(rate=Decimal("0.081"), valid_from=JAN)
    zev.vat_mode = mode
    zev.vat_number = "CHE-123.456.789 MWST" if mode == VatMode.REGISTERED else ""
    zev.save()
    people = factories.ParticipantFactory.create_batch(4, zev=zev)
    for p in people:
        meter(zev, p)
    confirm(owner_client, endpoint)
    invoices = [generate_invoice(p, JAN, END) for p in people]
    if mode == VatMode.INCLUSIVE:
        assert sum(row.subtotal_chf for row in invoices) == Decimal("227.01")
        assert sum(row.embedded_vat_chf for row in invoices) == Decimal("17.01")
        assert all(row.vat_chf == 0 for row in invoices)
    else:
        assert sum(row.vat_base_chf for row in invoices) == Decimal("210")
        assert all(row.vat_chf == Decimal("4.25") for row in invoices)


def test_demand_never_prices_percentages_or_reuses_a_confirmation(zev, owner_client, endpoint):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    base = factories.TariffFactory(zev=zev, energy_type="grid")
    factories.TariffPeriodFactory(tariff=base, price_chf_per_kwh=Decimal(".10"))
    surcharge = factories.TariffFactory(
        zev=zev, category="levies", energy_type="grid", billing_mode="percentage_of_energy",
    )
    factories.TariffPeriodFactory(tariff=surcharge, price_chf_per_kwh=None, percentage=Decimal("10"))
    confirm(owner_client, endpoint)
    assert generate_invoice(person, JAN, END).subtotal_chf == Decimal("291.84")
    new_version = endpoint.replace("demand/", "new-version/")
    for payload in ({"valid_from": "2026-02-03"}, {"valid_from": "2026-02-01", "price_chf_per_kw": "0"}):
        assert owner_client.post(new_version, payload, format="json").status_code == 400
    assert zev.tariffs.get(name="Connection").valid_to is None
    result = owner_client.post(new_version, {"valid_from": "2026-02-01", "price_chf_per_kw": "7.01234"}, format="json")
    assert result.status_code == 201, result.data
    assert result.data["price_chf_per_kw"] == "7.01234"
    assert not result.data["confirmed_months"]
    assert _build_contract_context(person, as_of=JAN)["demand_tariffs"] == [{"name": "Connection", "rate": "7"}]
    with pytest.raises(DynamicTariffError) as error:
        generate_invoice(person, JAN, date(2026, 2, 28))
    assert error.value.code == "demand_pending"
    assert error.value.as_dict()["month"] == "2026-02-01"
    assert error.value.as_dict()["tariff_id"] == str(result.data["id"])


def test_operator_intervals_and_clear(zev, endpoint, owner_client):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    zev.grid_connection_point = "CH01"
    zev.save()
    assert post(owner_client, endpoint, "preview").status_code == 400
    csv = "connection,start,kwh,quality\n" + "\n".join(
        f"CH01,{ts.isoformat()},4.5,substitute" for ts in quarter_hours(JAN)
    )
    data = {key: value for key, value in TERMS.items() if not key.startswith("peak")}
    data.update(connection="CH01", intervals=csv, operation="preview")
    result = owner_client.post(endpoint, data, format="json")
    assert result.status_code == 200, result.data
    assert result.data["peak_at"] == "2026-01-01T00:00:00+01:00"
    assert result.data["substitutes"] == 31 * 96
    assert Decimal(result.data["peak_kw"]) == 18
    data.update(operation="confirm", verified=True, digest=result.data["digest"])
    assert owner_client.post(endpoint, data, format="json").status_code == 200
    assert "intervals" not in zev.tariffs.get().demand_months[TERMS["month"]]["terms"]
    zev.grid_connection_point = "REPLACED"
    zev.save()
    stale = owner_client.post(endpoint, {"operation": "inspect", "month": TERMS["month"]}, format="json")
    assert stale.status_code == 200 and not stale.data["confirmed"]
    assert stale.data["shares"] == [] and stale.data["net_chf"] == "210.00"
    clear = {"month": TERMS["month"], "operation": "clear", "digest": stale.data["digest"]}
    assert owner_client.post(endpoint, clear, format="json").status_code == 204
    assert not zev.tariffs.get().demand_months


def test_earlier_drafts_require_regeneration_and_issued_invoices_require_correction(zev, owner_client, endpoint):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    old = factories.InvoiceFactory(zev=zev, participant=person)
    result = confirm(owner_client, endpoint)
    old.needs_demand_check = False  # stale candidate loaded before the tariff was added
    with pytest.raises(InvoiceApprovalError) as exc:
        approve_invoice(old)
    assert exc.value.details["code"] == "demand_regenerate"
    step = next(row for row in compute_readiness(zev, JAN, END)["steps"] if row["key"] == "generated")
    assert step["detail_data"]["demand_regenerate"] == 1
    old.status = InvoiceStatus.APPROVED
    old.save(update_fields=["status"])
    response = post(owner_client, endpoint, "confirm", verified=True, digest=result["digest"], previous_digest=result["digest"])
    assert response.status_code == 400


@pytest.mark.parametrize("corrupt", [False, True])
def test_restore_preserves_invoice_and_resets_attestation(zev, owner_client, endpoint, admin_user, corrupt):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    confirm(owner_client, endpoint)
    item = generate_invoice(person, JAN, END).items.get()
    if corrupt:
        item.demand_evidence["net_chf"] = "126.00"
        item.save()
    payload = io.BytesIO(export_and_clear(zev))
    if corrupt:
        with pytest.raises(ImportFailed):
            import_archive(payload, owner=admin_user)
        return
    restored = import_archive(payload, owner=admin_user)
    rate = Tariff.objects.get(zev_id=restored["zev_id"])
    assert rate.price_chf_per_kw == 7 and not rate.demand_months
    assert InvoiceItem.objects.get(invoice__zev_id=rate.zev_id).demand_evidence == item.demand_evidence
    with pytest.raises(DynamicTariffError) as error:
        preflight_invoice_generation(rate.zev, JAN, END)
    assert error.value.code == "demand_pending"


@pytest.mark.parametrize("correction", [{"minimum_kw": "35", "net_chf": "245"}, {"reference": "Grid corrected"}])
@pytest.mark.parametrize("issued", [False, True])
def test_restore_mid_correction_keeps_stale_draft_blocked(
    zev, owner_client, endpoint, admin_user, admin_client, correction, issued,
):
    a, b = factories.ParticipantFactory.create_batch(2, zev=zev)
    meter(zev, a)
    meter(zev, b)
    confirm(owner_client, endpoint)
    generate_invoice(a, JAN, END)
    stale = generate_invoice(b, JAN, END)
    confirm(owner_client, endpoint, **correction)
    current = generate_invoice(a, JAN, END)
    if issued:
        approve_invoice(current)

    restored = import_archive(io.BytesIO(export_and_clear(zev)), owner=admin_user)
    rate = Tariff.objects.get(zev_id=restored["zev_id"])
    endpoint = f"{ROOT}{rate.pk}/demand/"
    invoices = Invoice.objects.filter(zev=rate.zev)
    assert invoices.get(invoice_number=current.invoice_number).status == current.status
    draft = invoices.get(invoice_number=stale.invoice_number)
    result = confirm(admin_client, endpoint, **correction)
    assert [row["invoice_number"] for row in result["conflicts"]] == [draft.invoice_number]
    with pytest.raises(InvoiceApprovalError) as error:
        approve_invoice(draft)
    assert error.value.details["code"] == "demand_regenerate"
    replacement = generate_invoice(draft.participant, JAN, END)
    approve_invoice(replacement)
    assert replacement.subtotal_chf == current.subtotal_chf


def test_reconfirm_paid_shares_after_restore_keeps_issued_evidence(zev, owner_client, endpoint, admin_user, admin_client):
    people = factories.ParticipantFactory.create_batch(2, zev=zev)
    for person in people:
        meter(zev, person)
    confirm(owner_client, endpoint)
    for person in people:
        invoice = generate_invoice(person, JAN, END)
        approve_invoice(invoice)
        invoice.status = InvoiceStatus.PAID
        invoice.save(update_fields=["status"])

    restored = import_archive(io.BytesIO(export_and_clear(zev)), owner=admin_user)
    rate = Tariff.objects.get(zev_id=restored["zev_id"])
    endpoint = f"{ROOT}{rate.pk}/demand/"
    # A different connection or measured peak still conflicts, even below the same minimum.
    for change in ({"connection": "Other"}, {"peak_kw": "19"}):
        preview = post(admin_client, endpoint, "preview", **change)
        assert len(preview.data["conflicts"]) == 2
        result = post(admin_client, endpoint, "confirm", digest=preview.data["digest"], verified=True, **change)
        assert result.status_code == 400
    assert not confirm(admin_client, endpoint, reference="Grid 1")["conflicts"]
    lines = InvoiceItem.objects.filter(invoice__zev=rate.zev, invoice__status=InvoiceStatus.PAID)
    assert list(lines.values_list("demand_evidence__reference", flat=True)) == ["Grid 01", "Grid 01"]
    with patch("invoices.demand._grid_energy", wraps=_grid_energy) as scan:
        compute_readiness(rate.zev, JAN, END)
    scan.assert_not_called()


def test_issued_shares_accept_new_provenance_but_reject_inconsistent_peaks(zev, owner_client, endpoint, admin_user):
    a, b = factories.ParticipantFactory.create_batch(2, zev=zev)
    meter(zev, a)
    meter(zev, b)
    confirm(owner_client, endpoint)
    approve_invoice(generate_invoice(a, JAN, END))
    csv = "connection,start,kwh,quality\n" + "\n".join(
        f"C,{ts.isoformat()},4.5,measured" for ts in quarter_hours(JAN)
    )
    data = {key: value for key, value in TERMS.items() if not key.startswith("peak")}
    data.update(intervals=csv, operation="preview")
    preview = owner_client.post(endpoint, data, format="json")
    assert preview.status_code == 200 and not preview.data["conflicts"]
    data.update(
        operation="confirm", verified=True,
        digest=preview.data["digest"], previous_digest=preview.data["previous_digest"],
    )
    assert owner_client.post(endpoint, data, format="json").status_code == 200
    approve_invoice(generate_invoice(b, JAN, END))
    restored = import_archive(io.BytesIO(export_and_clear(zev)), owner=admin_user)
    lines = InvoiceItem.objects.filter(invoice__zev_id=restored["zev_id"])
    assert {line.demand_evidence["source"] for line in lines} == {"statement", "intervals"}
    item = lines.first()
    item.demand_evidence["peak_kw"] = "19"
    item.save()
    with pytest.raises(ImportFailed) as error:
        import_archive(io.BytesIO(export_and_clear(item.invoice.zev)), owner=admin_user)
    assert "Conflicting demand charges" in str(error.value.errors)


def test_restore_rejects_duplicate_recipient_even_for_drafts(zev, owner_client, endpoint, admin_user):
    a, b = factories.ParticipantFactory.create_batch(2, zev=zev)
    meter(zev, a)
    meter(zev, b)
    confirm(owner_client, endpoint)
    generate_invoice(a, JAN, END)
    duplicate = generate_invoice(b, JAN, END)
    Invoice.objects.filter(pk=duplicate.pk).update(participant=a)
    with pytest.raises(ImportFailed) as error:
        import_archive(io.BytesIO(export_and_clear(zev)), owner=admin_user)
    assert "Duplicate demand share" in str(error.value.errors)


@pytest.mark.parametrize("active", [False, True])
def test_only_overlapping_demand_tariff_rolls_back_batch_on_timeout(zev, owner_client, active):
    people = factories.ParticipantFactory.create_batch(2, zev=zev)
    data = tariff(zev)
    if not active:
        data["valid_from"] = "2026-02-01"
    result = owner_client.post(ROOT, data, format="json")
    assert result.status_code == 201
    if active:
        for person in people:
            meter(zev, person)
        confirm(owner_client, f"{ROOT}{result.data['id']}/demand/")
    # Progress runs before setup and before each participant.
    progress = Mock(side_effect=[None, None, SoftTimeLimitExceeded()])
    with pytest.raises(SoftTimeLimitExceeded):
        generate_invoices_for_zev(zev, JAN, END, on_progress=progress)
    assert Invoice.objects.filter(zev=zev, status=InvoiceStatus.DRAFT).count() == (0 if active else 1)


def test_overlapping_power_selection_does_not_suppress_energy(zev, owner_client):
    data = entry(tariffName="A")
    data["prices"]["power"] = [{
        **POWER, "months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
        "weekdays": "Mo Tu We Th Fr Sa Su".split(), "to": "23:59",
    }]
    payload = document(data, entry(tariffName="B", prices={"power": [POWER]}))
    source = {"zev": str(zev.pk), "url": "https://operator.example/tariffs.json"}
    with patch("tariffs.views_import.fetch_tariff_document", return_value=(payload, "b" * 64)):
        preview = owner_client.post(IMPORT + "preview/", source, format="json")
        selections = [{"key": c["key"]} for c in preview.data["candidates"] if c["status"] == "new"]
        assert len(selections) == 3
        response = owner_client.post(IMPORT + "apply/", {
            **source, "document_digest": "b" * 64, "selections": selections,
        }, format="json")
        assert response.status_code == 201, response.data
        assert len(response.data["errors"]) == 2
        assert zev.tariffs.get().billing_mode == "energy"


def test_second_rate_and_injected_version_terms_are_refused(zev, owner_client, endpoint):
    assert owner_client.post(ROOT, {**tariff(zev), "name": "Other"}, format="json").status_code == 400
    for extra in ({"demand_months": {"x": {}}}, {"published_power": [POWER]}, {"periods": [{}]}):
        response = owner_client.post(
            endpoint.replace("demand/", "new-version/"), {"valid_from": "2026-02-01", **extra}, format="json",
        )
        assert response.status_code == 400
        assert zev.tariffs.get().valid_to is None


def test_stale_confirmation_cannot_overwrite_another_review(zev, owner_client, endpoint):
    meter(zev, factories.ParticipantFactory(zev=zev))
    original = confirm(owner_client, endpoint)
    first, second = [post(owner_client, endpoint, "preview", reference=ref).data for ref in ("A", "B")]
    for plan, status in ((first, 200), (second, 400)):
        assert plan["previous_digest"] == original["digest"]
        response = post(owner_client, endpoint, "confirm", reference=plan["reference"], verified=True,
                        digest=plan["digest"], previous_digest=plan["previous_digest"])
        assert response.status_code == status
    assert zev.tariffs.get().demand_months[TERMS["month"]]["terms"]["reference"] == "A"


def test_paid_bearer_remains_in_batch_and_monthly_impacts(zev, owner_client, endpoint):
    a, b, c = factories.ParticipantFactory.create_batch(3, zev=zev)
    meter(zev, a)
    point = meter(zev, b)
    meter(zev, c)
    confirm(owner_client, endpoint)
    issued = generate_invoice(a, JAN, END)
    issued.status = InvoiceStatus.PAID
    issued.save(update_fields=["status"])
    type(a).objects.filter(pk=a.pk).update(anonymized_at=quarter_hours(JAN)[-1])
    with patch("invoices.demand._grid_energy", wraps=_grid_energy) as scan:
        result = generate_invoices_for_zev(zev, JAN, END)
    assert not result.failures and scan.call_count == 1
    assert [inv.subtotal_chf for inv in result.invoices] == [70, 70]
    type(a).objects.filter(pk=a.pk).update(valid_to=date(2026, 1, 15))
    targets = affected_participant_days(zev=zev, slots=[(point.pk, END, "consumption")])
    assert a.pk in targets[END]


def test_missing_tariff_cannot_erase_restored_share(zev, owner_client, endpoint):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    confirm(owner_client, endpoint)
    invoice = generate_invoice(person, JAN, END)
    zev.tariffs.all().delete()  # invoice-only archive, no live tariff
    with pytest.raises(DynamicTariffError) as error:
        generate_invoice(person, JAN, END)
    assert error.value.code == "demand_restore"
    assert invoice.items.get().total_chf == 210
    with pytest.raises(InvoiceApprovalError) as error:
        approve_invoice(invoice)
    assert error.value.details["code"] == "demand_restore"


def test_zero_paid_share_can_be_cancelled_without_payments(zev, owner_client, endpoint):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    confirm(owner_client, endpoint, peak_kw="0", minimum_kw="0", net_chf="0")
    invoice = generate_invoice(person, JAN, END)
    invoice.status = InvoiceStatus.PAID
    invoice.save(update_fields=["status"])
    cancel_invoice(invoice)
    assert invoice.status == InvoiceStatus.CANCELLED


def test_restore_rejects_impossible_ratios_below_aggregate_cap(zev, owner_client, endpoint, admin_user):
    people = factories.ParticipantFactory.create_batch(2, zev=zev)
    for person in people:
        meter(zev, person)
    confirm(owner_client, endpoint)
    items = [generate_invoice(person, JAN, END).items.get() for person in people]
    for item, amount in zip(items, (1, 209)):
        item.total_chf = item.unit_price_chf = Decimal(amount)
        item.save()
    with pytest.raises(ImportFailed):
        import_archive(io.BytesIO(export_and_clear(zev)), owner=admin_user)


def test_missing_and_null_masks_stage_a_rate_but_null_power_has_no_candidate():
    row = {k: v for k, v in POWER.items() if k != "months"}
    row["weekdays"] = None
    data = entry()
    data["prices"]["power"] = [row]
    demand, energy = parse_document(document(data)).candidates
    assert demand.is_importable and demand.published_power == [row]
    assert energy.is_importable
    data["prices"]["power"] = None
    assert len(parse_document(document(data)).candidates) == 1


def test_grid_only_across_two_months_and_batch_approval(zev, owner_client, endpoint):
    a, b, producer = factories.ParticipantFactory.create_batch(3, zev=zev)
    points = [meter(zev, a), meter(zev, b), meter(zev, producer, production=True)]
    january = confirm(owner_client, endpoint)
    assert Decimal(january["grid_kwh"]) == 744
    assert len(january["shares"]) == 2
    feb = date(2026, 2, 1)
    MeterReading.objects.bulk_create([
        MeterReading(metering_point=point, timestamp=ts, resolution="hourly", energy_kwh=Decimal(1),
                     direction="out" if point == points[-1] else "in")
        for point in points for ts in quarter_hours(feb)[::4]
    ])
    confirm(owner_client, endpoint, month=feb.isoformat(), peak_at="2026-02-08T08:00+01:00")
    end = month_end(feb)
    for person in (a, b):
        invoice = generate_invoice(person, JAN, end)
        assert invoice.items.filter(item_type="demand").count() == 2
        assert invoice.subtotal_chf == 210
    with patch("invoices.demand._grid_energy", wraps=_grid_energy) as scan:
        response = owner_client.post("/api/v1/invoices/invoices/approve-all/", {
            "zev_id": str(zev.pk), "period_start": str(JAN), "period_end": str(end),
        }, format="json")
    assert response.status_code == 200 and response.data == {"approved": 2}
    assert scan.call_count == 2


def test_settled_history_does_not_rescan_live_settings(zev, owner_client, endpoint):
    person = factories.ParticipantFactory(zev=zev)
    meter(zev, person)
    confirm(owner_client, endpoint)
    issued = generate_invoice(person, JAN, END)
    issued.status = InvoiceStatus.PAID
    issued.save(update_fields=["status"])
    zev.grid_connection_point = "Replacement"
    zev.save()
    with patch("invoices.demand._grid_energy", wraps=_grid_energy) as scan:
        pricing = next(row for row in compute_readiness(zev, JAN, END)["steps"] if row["key"] == "tariffs")
    assert not pricing.get("detail_data", {}).get("price_issues")
    scan.assert_not_called()


def test_ineligible_production_holder_blocks_the_split(zev, owner_client, endpoint):
    person = factories.ParticipantFactory(zev=zev)
    producer = factories.ParticipantFactory(zev=zev)
    meter(zev, person, "2")
    meter(zev, producer, production=True)
    type(producer).objects.filter(pk=producer.pk).update(valid_to=date(2026, 1, 15))
    assert post(owner_client, endpoint, "preview").status_code == 400


def test_disabled_community_cannot_confirm_month(zev, owner_client, endpoint):
    meter(zev, factories.ParticipantFactory(zev=zev))
    digest = post(owner_client, endpoint, "preview").data["digest"]
    type(zev).objects.filter(pk=zev.pk).update(disabled_at=quarter_hours(JAN)[0])
    assert post(owner_client, endpoint, "confirm", verified=True, digest=digest).status_code == 400
    assert not zev.tariffs.get().demand_months


def test_import_rechecks_after_concurrent_demand_creation(zev, owner_client):
    payload = document(entry(prices={"power": [POWER]}))
    source = {"zev": str(zev.pk), "url": "https://operator.example/tariffs.json"}

    def committed_while_waiting(zev_id):
        assert zev_id == zev.pk
        Tariff.objects.create(**{**tariff(zev), "zev": zev})

    with patch("tariffs.views_import.fetch_tariff_document", return_value=(payload, "a" * 64)):
        preview = owner_client.post(IMPORT + "preview/", source, format="json")
        row, = preview.data["candidates"]
        with patch("tariffs.importers.planner.lock_tariff_writes", side_effect=committed_while_waiting):
            response = owner_client.post(IMPORT + "apply/", {
                **source, "document_digest": "a" * 64, "selections": [{"key": row["key"]}],
            }, format="json")
    assert response.status_code == 200 and len(response.data["skipped"]) == 1
    assert zev.tariffs.get().name == "Connection"
