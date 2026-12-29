"""Engine tests for time-of-use bands on percentage-of-energy tariffs.

See ``docs/specs/2026-09-percentage-tariff-bands.md`` §5.2, §6. A percentage
band is resolved and itemised exactly as an energy band is; these tests pin
the numbers the spec's worked examples give.
"""
from datetime import date, datetime, time, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest

from accounts.models import VatRate
from metering.models import MeterReading, ReadingDirection
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, FeedInRole, PeriodType, Tariff, TariffCategory, TariffPeriod
from testing import factories
from testing.helpers import clear_vat_rates
from zev.models import AllocationMode, VatMode

from .band_labels import band_description, translations_for
from .engine import (
    DynamicPriceGapError, MissingPercentageGridBaseError, _build_description,
    generate_invoice, generate_invoices_for_zev, preflight_invoice_generation,
)
from .models import Charge, InvoiceGenerationRun, InvoiceItem, InvoiceStatus
from .readiness import compute_readiness, compute_readiness_many
from .test_dynamic_pricing import dynamic_tariff, generation_errors, make_source, store
from .test_helpers import make_invoice

pytestmark = pytest.mark.django_db
JANUARY = (date(2026, 1, 1), date(2026, 1, 31))


def _grid_tariff(zev, price="0.20000"):
    return factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=price)


def _percentage_tariff(
    zev, *, name="Local Surcharge", energy_type=EnergyType.LOCAL, category=TariffCategory.LEVIES,
):
    """60% for 10:00-16:00, 90% otherwise (two non-wrapping bands, §5.1)."""
    tariff = Tariff.objects.create(
        zev=zev, name=name, category=category,
        billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=energy_type,
        valid_from=date(2026, 1, 1),
    )
    TariffPeriod.objects.create(
        tariff=tariff, period_type=PeriodType.LOW, percentage=Decimal("90.00"),
        time_from=time(0, 0), time_to=time(10, 0),
    )
    TariffPeriod.objects.create(
        tariff=tariff, period_type=PeriodType.HIGH, percentage=Decimal("60.00"),
        time_from=time(10, 0), time_to=time(16, 0),
    )
    TariffPeriod.objects.create(
        tariff=tariff, period_type=PeriodType.BAND, percentage=Decimal("90.00"),
        time_from=time(16, 0), time_to=time(23, 59, 59),
    )
    return tariff


def _flat_percentage_tariff(zev, *, percentage="50.00", energy_type=EnergyType.LOCAL):
    tariff = Tariff.objects.create(
        zev=zev, name="Surcharge", category=TariffCategory.LEVIES,
        billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=energy_type,
        valid_from=date(2026, 1, 1),
    )
    TariffPeriod.objects.create(tariff=tariff, period_type=PeriodType.FLAT, percentage=Decimal(percentage))
    return tariff


def _participant_with_meters(*, production_mode=AllocationMode.PERSONAL, **zev_kwargs):
    participant = factories.ParticipantFactory(valid_from=date(2026, 1, 1))
    zev = participant.zev
    for field, value in zev_kwargs.items():
        setattr(zev, field, value)
    if zev_kwargs:
        zev.save(update_fields=list(zev_kwargs))
    consumption = factories.MeteringPointFactory(zev=zev)
    factories.MeteringPointAssignmentFactory(
        metering_point=consumption, participant=participant, valid_from=date(2026, 1, 1),
    )
    production = factories.MeteringPointFactory(
        zev=zev, meter_type=factories.MeteringPointType.PRODUCTION,
    )
    factories.MeteringPointAssignmentFactory(
        metering_point=production, participant=participant, allocation_mode=production_mode,
    )
    return participant, consumption, production


def _read(mp, hour, kwh, *, direction=ReadingDirection.IN):
    MeterReading.objects.create(
        metering_point=mp,
        timestamp=datetime(2026, 1, 15, hour, 0, tzinfo=timezone.utc),
        energy_kwh=Decimal(kwh),
        direction=direction,
    )


def _feed_in_percentage(zev, percentage="50"):
    return factories.percentage_tariff(
        zev, category=TariffCategory.ENERGY, energy_type=EnergyType.FEED_IN, percentage=percentage,
    )


class TestPercentageGridBase:
    def test_full_static_grid_coverage_skips_the_reading_scan(self):
        zev = factories.ZevFactory()
        factories.flat_tariff(
            zev, energy_type=EnergyType.GRID, valid_from=date(2025, 12, 1), valid_to=date(2026, 1, 14),
        )
        factories.flat_tariff(zev, energy_type=EnergyType.GRID, valid_from=date(2026, 1, 15), price="0")
        _percentage_tariff(zev)
        with patch("invoices.engine._billable_energy_types_by_reading") as requirements:
            preflight_invoice_generation(zev, *JANUARY)
        requirements.assert_not_called()

    @pytest.mark.parametrize("status,end", [
        (InvoiceStatus.APPROVED, JANUARY[1]),
        (InvoiceStatus.DRAFT, date(2026, 2, 1)),
    ])
    def test_blocked_recipient_does_not_prevent_a_charge_only_invoice(self, status, end):
        blocked, consumption, production = _participant_with_meters()
        zev = blocked.zev
        eligible = factories.ParticipantFactory(zev=zev)
        make_invoice(zev, blocked, status, (JANUARY[0], end))
        factories.flat_tariff(zev, energy_type=EnergyType.GRID, valid_to=date(2026, 1, 14))
        _flat_percentage_tariff(zev)
        _read(consumption, 12, "5")
        _read(production, 12, "5", direction=ReadingDirection.OUT)
        Charge.objects.create(zev=zev, description="Repair", amount_chf=100, charge_date=JANUARY[0])

        preflight_invoice_generation(zev, *JANUARY)
        result = generate_invoices_for_zev(zev, *JANUARY)
        assert [failure["participant_id"] for failure in result.failures] == [str(blocked.pk)]
        assert [invoice.participant_id for invoice in result.invoices] == [eligible.pk]
        assert result.invoices[0].items.get().total_chf == 50

    def test_blocked_members_draw_still_makes_shared_production_a_local_sale(self):
        blocked, consumption, production = _participant_with_meters(production_mode=AllocationMode.COMMUNITY)
        zev = blocked.zev
        factories.ParticipantFactory(zev=zev)
        make_invoice(zev, blocked, InvoiceStatus.APPROVED, JANUARY)
        _flat_percentage_tariff(zev)
        _read(consumption, 12, "5")
        _read(production, 12, "5", direction=ReadingDirection.OUT)
        with pytest.raises(MissingPercentageGridBaseError):
            preflight_invoice_generation(zev, *JANUARY)

    @pytest.mark.parametrize("energy_type", [EnergyType.LOCAL, EnergyType.GRID])
    def test_static_grid_expiry_blocks_single_and_batch_and_warns_in_readiness(self, admin_client, energy_type):
        participant, consumption, production = _participant_with_meters()
        zev = participant.zev
        factories.flat_tariff(zev, energy_type=EnergyType.GRID, valid_to=date(2026, 1, 14))
        # Neither a bandless successor nor another local price provides the base.
        factories.TariffFactory(zev=zev, energy_type=EnergyType.GRID, valid_from=date(2026, 1, 15))
        tariff = _flat_percentage_tariff(zev, energy_type=energy_type)
        _read(consumption, 12, "10")
        if energy_type == EnergyType.LOCAL:
            factories.flat_tariff(zev)
            _read(production, 12, "10", direction=ReadingDirection.OUT)

        for error in generation_errors(admin_client, participant, JANUARY):
            assert error["code"] == "missing_percentage_grid_base"
            assert error["tariff_id"] == str(tariff.pk) and error["tariff_name"] == tariff.name
            assert datetime.fromisoformat(error["missing_at"]) == datetime(2026, 1, 15, 12, tzinfo=timezone.utc)
            assert "source_id" not in error
        assert not InvoiceGenerationRun.objects.filter(zev=zev).exists()

        single = compute_readiness(zev, *JANUARY)
        bulk = compute_readiness_many(zev, [JANUARY[0]])[0]
        for result in (single, bulk):
            step = next(s for s in result["steps"] if s["key"] == "tariffs")
            assert (step["status"], step["count"], step["link"]) == ("warn", 17, "/tariffs")
            assert step["detail_data"]["price_issues"] == ["missing_percentage_grid_base"]

    def test_mixed_local_sale_and_export_report_the_same_missing_base(self, admin_client):
        participant, consumption, production = _participant_with_meters()
        local = _flat_percentage_tariff(participant.zev)
        _feed_in_percentage(participant.zev)
        _read(consumption, 12, "4")
        _read(production, 12, "10", direction=ReadingDirection.OUT)

        single, batch = generation_errors(admin_client, participant, JANUARY)
        assert single == batch
        assert single["code"] == "missing_percentage_grid_base"
        assert single["tariff_id"] == str(local.pk)
        draft = make_invoice(participant.zev, participant, period=JANUARY)
        preview = admin_client.post(f"/api/v1/invoices/invoices/{draft.pk}/calculation-preview/")
        assert preview.status_code == 409 and preview.json() == single

    def test_a_grid_fee_still_contributes_after_the_energy_price_expires(self):
        participant, consumption, production = _participant_with_meters()
        zev = participant.zev
        factories.flat_tariff(zev, energy_type=EnergyType.GRID, valid_to=date(2026, 1, 14))
        factories.flat_tariff(zev, energy_type=EnergyType.GRID, category=TariffCategory.GRID_FEES, price="0.05")
        tariff = _flat_percentage_tariff(zev)
        _read(consumption, 12, "4")
        _read(production, 12, "4", direction=ReadingDirection.OUT)
        preflight_invoice_generation(zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert invoice.items.get(description__startswith=tariff.name, is_local_sale=False).total_chf == Decimal("0.10")

    @pytest.mark.parametrize("prices", [("0",), ("0.20", "-0.20")])
    def test_explicitly_zero_grid_base_is_priced(self, prices):
        participant, consumption, production = _participant_with_meters()
        for price in prices:
            _grid_tariff(participant.zev, price)
        _flat_percentage_tariff(participant.zev)
        _read(consumption, 12, "5")
        _read(production, 12, "5", direction=ReadingDirection.OUT)
        preflight_invoice_generation(participant.zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert invoice.total_local_kwh == invoice.total_local_sold_kwh == 5
        assert invoice.items.filter(description__startswith="Surcharge", total_chf=0).exists()

    @pytest.mark.parametrize("local", [True, False])
    def test_only_billable_nonzero_bands_need_a_base(self, local):
        participant, consumption, production = _participant_with_meters()
        tariff = _percentage_tariff(participant.zev)
        if local:
            tariff.periods.filter(period_type=PeriodType.HIGH).update(percentage=0)
            _read(production, 12, "5", direction=ReadingDirection.OUT)
        _read(consumption, 12, "5")
        preflight_invoice_generation(participant.zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert not invoice.items.filter(description__startswith=tariff.name).exists()

    def test_preview_and_replacement_keep_the_issued_invoice_on_a_missing_base(self, admin_client):
        participant, consumption, production = _participant_with_meters()
        grid = _grid_tariff(participant.zev)
        _flat_percentage_tariff(participant.zev)
        _read(consumption, 12, "5")
        _read(production, 12, "5", direction=ReadingDirection.OUT)
        invoice = generate_invoice(participant, *JANUARY)
        invoice.status = InvoiceStatus.APPROVED
        invoice.save(update_fields=["status"])
        items = list(invoice.items.order_by("id").values_list("id", "total_chf"))
        grid.valid_to = date(2026, 1, 14)
        grid.save(update_fields=["valid_to"])

        for action in ("calculation-preview", "replace"):
            response = admin_client.post(f"/api/v1/invoices/invoices/{invoice.pk}/{action}/")
            assert response.status_code == 409
            assert response.data["code"] == "missing_percentage_grid_base"
            invoice.refresh_from_db()
            assert invoice.status == InvoiceStatus.APPROVED and participant.invoices.count() == 1
            assert list(invoice.items.order_by("id").values_list("id", "total_chf")) == items


class TestPercentageFeedInBilling:
    @pytest.mark.parametrize("mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
    @pytest.mark.parametrize("bandless_grid", [False, True])
    def test_export_needs_a_priced_grid_tariff(self, admin_client, mode, bandless_grid):
        participant, _, production = _participant_with_meters(production_mode=mode)
        tariff = _feed_in_percentage(participant.zev)
        if bandless_grid:
            factories.TariffFactory(zev=participant.zev, energy_type=EnergyType.GRID)
        _read(production, 12, "10", direction=ReadingDirection.OUT)

        for error in generation_errors(admin_client, participant, JANUARY):
            assert error["code"] == "missing_feed_in_grid_base"
            assert "needs a priced grid tariff for exports" in error["error"]
            assert error["tariff_name"] == tariff.name
            assert datetime.fromisoformat(error["missing_at"]) == datetime(2026, 1, 15, 12, tzinfo=timezone.utc)
            assert "source_id" not in error

    @pytest.mark.parametrize(("percentage", "grid_price"), [("0", None), ("50", "0")])
    def test_zero_band_and_zero_grid_price_are_valid(self, percentage, grid_price):
        participant, consumption, production = _participant_with_meters()
        _feed_in_percentage(participant.zev, percentage)
        if grid_price is not None:
            _grid_tariff(participant.zev, grid_price)
        _read(consumption, 12, "5")
        _read(production, 12, "10", direction=ReadingDirection.OUT)

        preflight_invoice_generation(participant.zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert invoice.total_feed_in_kwh == 5
        assert invoice.local_sale_feed_in_chf == invoice.subtotal_chf == 0
        assert invoice.items.filter(item_type=InvoiceItem.ItemType.FEED_IN).exists() == (percentage != "0")

    @pytest.mark.parametrize("missing", ["grid", "bands"])
    def test_incomplete_benchmark_does_not_count_just_the_add_on(self, missing):
        participant, consumption, production = _participant_with_meters()
        factories.flat_tariff(participant.zev, price="0.30")
        hkn = factories.flat_tariff(participant.zev, energy_type=EnergyType.FEED_IN, price="0.01")
        hkn.feed_in_role = FeedInRole.ADD_ON
        hkn.save()
        percentage = _feed_in_percentage(participant.zev)
        if missing == "bands":
            _grid_tariff(participant.zev)
            percentage.periods.all().delete()
        _read(consumption, 12, "10")
        _read(production, 12, "10", direction=ReadingDirection.OUT)

        preflight_invoice_generation(participant.zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert invoice.local_sale_feed_in_chf is None
        assert invoice.local_sale_chf == Decimal("3.00")

    @pytest.mark.parametrize("itemize", [False, True])
    @pytest.mark.parametrize("grid_price", ["0.20000", "-0.20000"])
    def test_personal_exports_use_percentage_bands(self, itemize, grid_price):
        participant, _, production = _participant_with_meters(itemize_tariff_bands=itemize)
        _grid_tariff(participant.zev, grid_price)
        _percentage_tariff(
            participant.zev, name="Export", energy_type=EnergyType.FEED_IN, category=TariffCategory.ENERGY,
        )
        _read(production, 12, "10", direction=ReadingDirection.OUT)
        _read(production, 20, "5", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, *JANUARY)
        items = list(invoice.items.filter(item_type=InvoiceItem.ItemType.FEED_IN))
        sign = -1 if Decimal(grid_price) > 0 else 1
        assert invoice.total_feed_in_kwh == 15
        assert invoice.subtotal_chf == sign * Decimal("2.10")
        if itemize:
            assert len(items) == 2
            noon = next(item for item in items if "60%" in item.description)
            evening = next(item for item in items if "90%" in item.description)
            assert (noon.quantity_kwh, noon.total_chf) == (10, sign * Decimal("1.20"))
            assert (evening.quantity_kwh, evening.total_chf) == (5, sign * Decimal("0.90"))
        else:
            assert len(items) == 1
            assert items[0].quantity_kwh == 15
            assert "Ø 70%" in items[0].description

    def test_personal_and_weighted_shared_exports_keep_separate_groups(self):
        participant, _, production = _participant_with_meters()
        other = factories.ParticipantFactory(zev=participant.zev, allocation_weight=Decimal("3"))
        shared = factories.MeteringPointFactory(
            zev=participant.zev, meter_type=factories.MeteringPointType.PRODUCTION,
        )
        factories.MeteringPointAssignmentFactory(
            metering_point=shared, participant=participant, allocation_mode=AllocationMode.COMMUNITY,
        )
        _grid_tariff(participant.zev)
        _feed_in_percentage(participant.zev)
        _read(production, 12, "10", direction=ReadingDirection.OUT)
        _read(shared, 12, "10", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, *JANUARY)
        items = invoice.items.filter(item_type=InvoiceItem.ItemType.FEED_IN)
        assert items.count() == 2
        share = items.get(description__contains="Gemeinschaftsanteil")
        assert (share.quantity_kwh, share.total_chf) == (Decimal("2.50"), Decimal("-0.25"))
        assert (invoice.total_feed_in_kwh, invoice.subtotal_chf) == (Decimal("12.50"), Decimal("-1.25"))
        other_invoice = generate_invoice(other, *JANUARY)
        assert (other_invoice.total_feed_in_kwh, other_invoice.subtotal_chf) == (Decimal("7.50"), Decimal("-0.75"))

    def test_shared_local_sale_and_export_include_direct_and_percentage_rates(self):
        participant, consumption, production = _participant_with_meters(production_mode=AllocationMode.COMMUNITY)
        factories.ParticipantFactory(zev=participant.zev)
        _grid_tariff(participant.zev)
        factories.flat_tariff(participant.zev, energy_type=EnergyType.LOCAL, price="0.30")
        factories.flat_tariff(participant.zev, energy_type=EnergyType.FEED_IN, price="0.02")
        _feed_in_percentage(participant.zev)
        _read(consumption, 12, "10")
        _read(production, 12, "20", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, *JANUARY)

        # Half of each 10 kWh pool. Both export rates apply to the same 5 kWh.
        assert invoice.total_local_sold_kwh == invoice.total_feed_in_kwh == 5
        assert invoice.local_sale_feed_in_chf == Decimal("0.60")
        assert invoice.subtotal_chf == Decimal("0.90")  # 3.00 consumed - 1.50 sold - 0.60 exported

    @pytest.mark.parametrize(("vat_mode", "base", "credit"), [
        (VatMode.NOT_REGISTERED, "0.2", "-10.00"),
        (VatMode.INCLUSIVE, "0.2162", "-10.81"),
        (VatMode.REGISTERED, "0.2", "-10.00"),
    ])
    def test_feed_in_uses_the_existing_percentage_vat_rules(self, vat_mode, base, credit):
        clear_vat_rates()
        VatRate.objects.create(rate=Decimal("0.0810"), valid_from=JANUARY[0])
        participant, consumption, production = _participant_with_meters(
            vat_mode=vat_mode, vat_number="CHE-123.456.789" if vat_mode == VatMode.REGISTERED else "",
        )
        _grid_tariff(participant.zev, "0.15")
        factories.flat_tariff(
            participant.zev, energy_type=EnergyType.GRID, category=TariffCategory.GRID_FEES, price="0.05",
        )
        _feed_in_percentage(participant.zev)
        _read(consumption, 12, "100")
        _read(production, 12, "200", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, *JANUARY)
        item = invoice.items.get(item_type=InvoiceItem.ItemType.FEED_IN)

        assert item.total_chf == invoice.subtotal_chf == Decimal(credit)
        assert f"50% von CHF {base}/kWh" in item.description
        assert invoice.vat_chf == Decimal("0.00")
        assert invoice.vat_base_chf == (Decimal("0.00") if vat_mode == VatMode.REGISTERED else None)
        assert invoice.embedded_vat_chf == (Decimal("0.00") if vat_mode == VatMode.INCLUSIVE else None)
        assert invoice.local_sale_feed_in_chf == -Decimal(credit)

    @pytest.mark.parametrize(("price", "base", "total"), [
        ("0.20", "0.2162", "-10.81"),
        ("-0.20", "-0.2162", "10.81"),
    ])
    def test_feed_in_levy_uses_gross_grid_base_without_adding_vat(self, price, base, total):
        clear_vat_rates()
        VatRate.objects.create(rate=Decimal("0.0810"), valid_from=JANUARY[0])
        participant, consumption, production = _participant_with_meters(vat_mode=VatMode.INCLUSIVE)
        _grid_tariff(participant.zev, price)
        factories.percentage_tariff(participant.zev, energy_type=EnergyType.FEED_IN, category=TariffCategory.LEVIES)
        _read(consumption, 12, "100")
        _read(production, 12, "200", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, *JANUARY)
        item = invoice.items.get(item_type=InvoiceItem.ItemType.FEED_IN)
        assert f"50% von CHF {base}/kWh" in item.description
        assert item.total_chf == invoice.subtotal_chf == Decimal(total)
        assert invoice.embedded_vat_chf == Decimal("0.00")
        assert invoice.local_sale_feed_in_chf == -Decimal(total)


class TestPercentageFeedInDynamicGrid:
    @pytest.mark.parametrize("mode", [AllocationMode.PERSONAL, AllocationMode.COMMUNITY])
    def test_only_nonzero_export_bands_need_the_dynamic_grid_price(self, mode):
        participant, _, production = _participant_with_meters(production_mode=mode)
        source = make_source()
        dynamic_tariff(participant.zev, source)
        tariff = _percentage_tariff(participant.zev, energy_type=EnergyType.FEED_IN)
        tariff.periods.filter(period_type=PeriodType.HIGH).update(percentage=Decimal("0"))
        # Neither an expired rate nor a tariff awaiting bands needs a noon price.
        factories.percentage_tariff(participant.zev, energy_type=EnergyType.FEED_IN, valid_to=date(2026, 1, 14))
        factories.TariffFactory(
            zev=participant.zev, billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.FEED_IN,
        )
        _read(production, 12, "10", direction=ReadingDirection.OUT)
        _read(production, 20, "5", direction=ReadingDirection.OUT)

        evening = datetime(2026, 1, 15, 20, tzinfo=timezone.utc)
        with pytest.raises(DynamicPriceGapError) as preflight:
            preflight_invoice_generation(participant.zev, *JANUARY)
        with pytest.raises(DynamicPriceGapError) as generation:
            generate_invoice(participant, *JANUARY)
        assert preflight.value.missing_at == generation.value.missing_at == evening
        assert not participant.invoices.exists()

        store(source, evening, "0.32")
        preflight_invoice_generation(participant.zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert invoice.total_feed_in_kwh == 15
        assert invoice.items.get().quantity_kwh == 5
        assert invoice.subtotal_chf == Decimal("-1.44")  # 5 × 90% × 0.32

    @pytest.mark.parametrize(("percentage", "expected"), [("0", Decimal("0.00")), ("50", None)])
    def test_comparison_alone_does_not_require_dynamic_grid_prices(self, percentage, expected):
        participant, consumption, production = _participant_with_meters()
        dynamic_tariff(participant.zev, make_source())
        _feed_in_percentage(participant.zev, percentage)
        factories.flat_tariff(participant.zev, energy_type=EnergyType.LOCAL, price="0.30")
        _read(production, 12, "10", direction=ReadingDirection.OUT)
        _read(consumption, 12, "10")

        preflight_invoice_generation(participant.zev, *JANUARY)
        invoice = generate_invoice(participant, *JANUARY)
        assert invoice.local_sale_feed_in_chf == expected
        assert invoice.local_sale_chf == Decimal("3.00")
        assert invoice.subtotal_chf == 0


class TestBandsPriceByTimestamp:
    def test_consumer_readings_are_priced_at_the_resolved_bands_percentage(self):
        # energy_type=GRID: the reading needs no matching production, since
        # unmatched consumption draws straight from the grid.
        participant, consumption, _production = _participant_with_meters()
        _grid_tariff(participant.zev, "0.20000")
        _percentage_tariff(participant.zev, energy_type=EnergyType.GRID)
        _read(consumption, 12, "10.0")  # 60% band -> 0.20 * 0.60 = 0.12/kWh
        _read(consumption, 20, "10.0")  # 90% band -> 0.20 * 0.90 = 0.18/kWh

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        items = list(invoice.items.filter(description__startswith="Local Surcharge"))
        assert len(items) == 1  # blended, itemisation off by default
        assert items[0].total_chf == Decimal("3.00")  # 10*0.12 + 10*0.18

    def test_producer_local_credit_at_noon_uses_the_noon_band(self):
        participant, consumption, production = _participant_with_meters()
        _grid_tariff(participant.zev, "0.20000")
        _percentage_tariff(participant.zev)
        _read(consumption, 12, "6.0")
        _read(production, 12, "6.0", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        credits = invoice.items.filter(
            description__startswith="Local Surcharge", total_chf__lt=0,
        )
        assert credits.count() == 1
        # local_sold = 6.0 kWh at 60% of 0.20 = 0.12/kWh -> -0.72
        assert credits.first().total_chf == Decimal("-0.72")

    def test_single_flat_band_description_matches_the_pre_band_format(self):
        participant, consumption, _production = _participant_with_meters()
        _grid_tariff(participant.zev, "0.32000")
        tariff = _flat_percentage_tariff(participant.zev, percentage="50.00", energy_type=EnergyType.GRID)
        _read(consumption, 12, "6.0")

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        item = invoice.items.get(description__startswith=tariff.name)
        assert item.description == "Surcharge (50% von CHF 0.32/kWh)"


class TestZeroPercentBand:
    def test_a_zero_percent_band_produces_no_line_and_needs_no_grid_base(self):
        # energy_type=LOCAL with production matching consumption: the grid
        # quantity is 0, so the (gapped) dynamic GRID tariff is never asked to
        # price anything directly — only the percentage tariff's own base
        # lookup could reach it, and a 0% band must not make that lookup.
        participant, consumption, production = _participant_with_meters()
        source = DynamicTariffSource.objects.create(
            label="Grid", url="https://example.test/grid", tariff_type="grid",
        )
        Tariff.objects.create(
            zev=participant.zev, name="Grid (dynamic)", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1), dynamic_source=source,
        )
        # No DynamicPricePoint stored at all: the grid series has a gap
        # everywhere. A 0% percentage band must not need it.
        _flat_percentage_tariff(participant.zev, percentage="0.00", energy_type=EnergyType.LOCAL)
        _read(consumption, 12, "10.0")
        _read(production, 12, "10.0", direction=ReadingDirection.OUT)

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))

        assert not invoice.items.filter(description__startswith="Surcharge").exists()

    def test_preflight_does_not_require_the_grid_base_when_every_band_is_zero(self):
        participant, consumption, production = _participant_with_meters()
        source = DynamicTariffSource.objects.create(
            label="Grid", url="https://example.test/grid2", tariff_type="grid",
        )
        Tariff.objects.create(
            zev=participant.zev, name="Grid (dynamic)", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1), dynamic_source=source,
        )
        _flat_percentage_tariff(participant.zev, percentage="0.00", energy_type=EnergyType.LOCAL)
        _read(consumption, 12, "10.0")
        _read(production, 12, "10.0", direction=ReadingDirection.OUT)

        # Would raise DynamicPriceGapError if the (unpriced) grid base were
        # required at this timestamp.
        preflight_invoice_generation(participant.zev, date(2026, 1, 1), date(2026, 1, 31))

    def test_preflight_still_requires_the_grid_base_for_a_nonzero_band(self):
        participant, consumption, production = _participant_with_meters()
        source = DynamicTariffSource.objects.create(
            label="Grid", url="https://example.test/grid3", tariff_type="grid",
        )
        Tariff.objects.create(
            zev=participant.zev, name="Grid (dynamic)", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1), dynamic_source=source,
        )
        _flat_percentage_tariff(participant.zev, percentage="10.00", energy_type=EnergyType.LOCAL)
        _read(consumption, 12, "10.0")
        _read(production, 12, "10.0", direction=ReadingDirection.OUT)

        with pytest.raises(DynamicPriceGapError):
            preflight_invoice_generation(participant.zev, date(2026, 1, 1), date(2026, 1, 31))
        step = next(s for s in compute_readiness(participant.zev, *JANUARY)["steps"] if s["key"] == "tariffs")
        assert step["detail_data"]["price_issues"] == ["dynamic_price_gap"]


class TestBandItemisation:
    def test_itemisation_on_gives_one_line_per_band_summing_to_the_group_total(self):
        participant, consumption, _production = _participant_with_meters(itemize_tariff_bands=True)
        _grid_tariff(participant.zev, "0.20000")
        tariff = _percentage_tariff(participant.zev, energy_type=EnergyType.GRID)
        _read(consumption, 12, "10.0")  # 60% band
        _read(consumption, 20, "10.0")  # 90% band (evening BAND period)

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
        items = list(invoice.items.filter(description__startswith=tariff.name))

        assert len(items) == 2
        tr = translations_for(participant.zev.invoice_language or "de")
        used_periods = [
            p for p in tariff.periods.all()
            if p.percentage in (Decimal("60.00"), Decimal("90.00")) and p.period_type != PeriodType.LOW
        ]
        by_band = {
            f"{tariff.name} – {band_description(period, tr)}": period
            for period in used_periods
        }
        descriptions = {item.description for item in items}
        # Each line names its own band (dash-joined) and carries that band's
        # own percentage, not a blend.
        for prefix, period in by_band.items():
            matching = [d for d in descriptions if d.startswith(prefix)]
            assert len(matching) == 1, descriptions
            pct_str = f"{period.percentage:f}".rstrip("0").rstrip(".")
            assert f"{pct_str}%" in matching[0]
        assert sum((item.total_chf for item in items), Decimal("0")) == Decimal("3.00")

    def test_itemisation_off_with_differing_bands_shows_the_blended_average(self):
        participant, consumption, _production = _participant_with_meters(itemize_tariff_bands=False)
        _grid_tariff(participant.zev, "0.20000")
        tariff = _percentage_tariff(participant.zev, energy_type=EnergyType.GRID)
        _read(consumption, 12, "10.0")  # 60% band
        _read(consumption, 20, "10.0")  # 90% band

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
        items = list(invoice.items.filter(description__startswith=tariff.name))

        assert len(items) == 1
        # blended: (10*0.12 + 10*0.18) / 20 base of 0.20*20=4.00 -> effective 75.00%
        assert "Ø" in items[0].description
        assert "75%" in items[0].description

    def test_itemisation_off_ignores_zero_bands_when_naming_the_percentage(self):
        participant, consumption, _production = _participant_with_meters(itemize_tariff_bands=False)
        _grid_tariff(participant.zev, "0.20000")
        tariff = Tariff.objects.create(
            zev=participant.zev, name="Midday Free", category=TariffCategory.LEVIES,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.BAND, percentage=Decimal("90.00"),
            time_from=time(0, 0), time_to=time(10, 0),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.BAND, percentage=Decimal("0.00"),
            time_from=time(10, 0), time_to=time(16, 0),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.BAND, percentage=Decimal("90.00"),
            time_from=time(16, 0), time_to=time(23, 59, 59),
        )
        _read(consumption, 12, "10.0")  # 0% band: no quantity on the line
        _read(consumption, 20, "10.0")  # 90% band

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
        items = list(invoice.items.filter(description__startswith=tariff.name))

        # Only the 90% hours reach the line, so it is billed at exactly 90%
        # and must not read as an average.
        assert len(items) == 1
        assert "Ø" not in items[0].description
        assert "90%" in items[0].description


def _blend_tariff(zev):
    """50% before 10:00, 70% after."""
    tariff = Tariff.objects.create(
        zev=zev, name="Blend", category=TariffCategory.LEVIES,
        billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.GRID,
        valid_from=date(2026, 1, 1),
    )
    TariffPeriod.objects.create(
        tariff=tariff, period_type=PeriodType.LOW, percentage=Decimal("50.00"),
        time_from=time(0, 0), time_to=time(10, 0),
    )
    TariffPeriod.objects.create(
        tariff=tariff, period_type=PeriodType.HIGH, percentage=Decimal("70.00"),
        time_from=time(10, 0), time_to=time(23, 59, 59),
    )
    return tariff


class TestBlendedPercentageWithNonPositiveBase:
    def test_negative_grid_base_shows_a_positive_blend(self):
        participant, consumption, _production = _participant_with_meters(
            itemize_tariff_bands=False, invoice_language="de",
        )
        _grid_tariff(participant.zev, "-0.20000")
        _blend_tariff(participant.zev)
        _read(consumption, 8, "1.0")
        _read(consumption, 12, "1.0")

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
        item = invoice.items.get(description__startswith="Blend")

        # raw base -0.40, billed -0.24 -> 60%, not -60%
        assert item.description == "Blend (Ø 60% von CHF -0.2/kWh)"
        assert item.total_chf == Decimal("-0.24")

    @pytest.mark.parametrize(("noon_price", "total"), [
        ("-0.20000", "-0.04"),  # base 0.00: no ratio exists
        ("-0.19000", "-0.03"),  # base +0.01: the ratio would read 330%
    ])
    def test_mixed_sign_grid_bases_omit_the_blend(self, noon_price, total):
        participant, consumption, _production = _participant_with_meters(
            itemize_tariff_bands=False, invoice_language="de",
        )
        grid = Tariff.objects.create(
            zev=participant.zev, name="Grid", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.GRID,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=grid, period_type=PeriodType.LOW, price_chf_per_kwh=Decimal("0.20000"),
            time_from=time(0, 0), time_to=time(10, 0),
        )
        TariffPeriod.objects.create(
            tariff=grid, period_type=PeriodType.HIGH, price_chf_per_kwh=Decimal(noon_price),
            time_from=time(10, 0), time_to=time(23, 59, 59),
        )
        _blend_tariff(participant.zev)
        _read(consumption, 8, "1.0")
        _read(consumption, 12, "1.0")

        invoice = generate_invoice(participant, date(2026, 1, 1), date(2026, 1, 31))
        item = invoice.items.get(description__startswith="Blend")

        assert item.description == "Blend"
        assert item.total_chf == Decimal(total)

    def test_community_line_without_a_blend_keeps_the_marker(self):
        tariff = _blend_tariff(factories.ZevFactory())

        description = _build_description(
            tariff, date(2026, 1, 1), date(2026, 1, 31), Decimal("2"), "de", bucket="shared",
        )

        assert description == "Blend (Gemeinschaftsanteil)"
