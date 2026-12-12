"""Invoice arithmetic through the same interface used by generation."""

from datetime import date, datetime, timezone
from decimal import Decimal as D
from uuid import UUID

import pytest

from .pricing import (
    BillableReading, ChargeAmount, EnergyRate, FeedInRates, FixedFee, ItemAccumulator, PercentageRate,
    TariffTreatment, price_invoice,
)

DAY = date(2026, 1, 1)
MORNING = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)
AFTERNOON = datetime(2026, 1, 1, 14, tzinfo=timezone.utc)
SWISS_MIDNIGHT = datetime(2025, 12, 31, 23, tzinfo=timezone.utc)
LOCAL, GRID, FEED_IN, LEVY, FEE, HIGH, LOW = (UUID(int=i) for i in range(1, 8))
QUARTER_HOUR = "15min"


class ResolvedPrices:
    def __init__(self, *, energy=None, percentage=None, feed_in=(), export_error=None):
        self.energy = energy or {}
        self.percentage = percentage or {}
        self.feed_in = feed_in
        self.export_error = export_error
        self.lookups = []

    def rates(self, energy_type, ts, day, *, reading_resolution):
        self.lookups.append((energy_type, ts, reading_resolution))
        return self.energy[energy_type, ts], self.percentage.get((energy_type, ts), ())

    def feed_in_rates(self, ts, day, *, reading_resolution, required):
        self.lookups.append(("feed_in", ts, reading_resolution, required))
        if required and self.export_error is not None:
            raise self.export_error
        if self.feed_in is None:
            return None
        benchmark = sum(rate.price for rate in self.feed_in) if self.feed_in else None
        return FeedInRates(self.feed_in, (), benchmark)


@pytest.mark.parametrize(
    "gross_rate, vat_rate, subtotal, vat_base, pass_through, embedded_vat, vat, rounding, total",
    [
        (None, None, "1.73", None, "0", None, "0", "0.02", "1.75"),
        (None, D("0.081"), "1.73", D("1.83"), "0.40", None, "0.15", "0.02", "1.90"),
        (D("0.081"), None, "1.82", None, "0", D("0.09"), "0", "-0.02", "1.80"),
    ],
)
def test_prices_personal_and_shared_energy_with_fees_and_charges(
    gross_rate, vat_rate, subtotal, vat_base, pass_through, embedded_vat, vat, rounding, total,
):
    result = price_invoice(
        [
            BillableReading(MORNING, DAY, D("5"), is_production=False, reading_resolution=QUARTER_HOUR),
            BillableReading(AFTERNOON, DAY, D("3"), is_production=True, reading_resolution=QUARTER_HOUR),
            BillableReading(MORNING, DAY, D("4"), is_production=False, reading_resolution=QUARTER_HOUR, community_share=D("0.25")),
            BillableReading(AFTERNOON, DAY, D("3"), is_production=True, reading_resolution=QUARTER_HOUR, community_share=D("0.25")),
        ],
        consumption_by_ts={MORNING: D("10"), AFTERNOON: D("2")},
        production_by_ts={MORNING: D("4"), AFTERNOON: D("6")},
        rates=ResolvedPrices(
            energy={
                ("local", MORNING): (EnergyRate(LOCAL, D("0.13"), None),),
                ("local", AFTERNOON): (EnergyRate(LOCAL, D("0.13"), None),),
                ("grid", MORNING): (EnergyRate(GRID, D("0.203"), None),),
            },
            percentage={
                ("local", ts): (PercentageRate(LEVY, D("0.10"), D("0.20"), None),)
                for ts in (MORNING, AFTERNOON)
            },
            feed_in=(EnergyRate(FEED_IN, D("0.085"), None),),
        ),
        tariffs={
            LOCAL: TariffTreatment(),
            GRID: TariffTreatment(bears_input_vat=True),
            FEED_IN: TariffTreatment(is_feed_in=True),
            LEVY: TariffTreatment(is_percentage=True),
            FEE: TariffTreatment(bears_input_vat=True),
        },
        fixed_fees=[FixedFee(FEE, D("1"), D("0.333"), bucket="shared")],
        charges=[ChargeAmount(D("0.22")), ChargeAmount(D("0.40"), pass_through=True)],
        gross_rate=gross_rate,
        vat_rate=vat_rate,
        rounding_step=D("0.05"),
    )

    totals = result.totals
    assert totals.total_local_kwh == D("2.4")
    assert totals.total_grid_kwh == D("3.6")
    assert totals.total_feed_in_kwh == D("2.5")
    assert totals.total_local_sold_kwh == D("1.25")
    assert totals.local_sale_chf == D("0.29")
    assert totals.local_sale_feed_in_chf == D("0.11")
    assert totals.subtotal_chf == D(subtotal)
    assert totals.vat_base_chf == vat_base
    assert totals.pass_through_chf == D(pass_through)
    assert totals.embedded_vat_chf == embedded_vat
    assert totals.vat_chf == D(vat)
    assert totals.rounding_chf == D(rounding)
    assert totals.total_chf == D(total)

    assert [(line.tariff_id, line.bucket, line.quantity) for line in result.lines] == [
        (LOCAL, "default", D("2")),
        (LEVY, "default", D("2")),
        (GRID, "default", D("3")),
        (LOCAL, "producer_credit", D("1")),
        (LEVY, "producer_credit", D("1")),
        (FEED_IN, "default", D("2")),
        (LOCAL, "shared", D("0.4")),
        (LEVY, "shared", D("0.4")),
        (GRID, "shared", D("0.6")),
        (LOCAL, "shared_producer_credit", D("0.25")),
        (LEVY, "shared_producer_credit", D("0.25")),
        (FEED_IN, "shared", D("0.5")),
        (FEE, "shared", D("1")),
    ]
    line_amounts = {(line.tariff_id, line.bucket): (line.unit_price, line.total) for line in result.lines}
    assert line_amounts[LOCAL, "producer_credit"] == (D("-0.13"), D("-0.13"))
    if gross_rate is None:
        assert line_amounts[GRID, "default"] == (D("0.203"), D("0.61"))
        assert line_amounts[FEE, "shared"] == (D("0.333"), D("0.33"))
    else:
        assert line_amounts[GRID, "default"] == (D("0.21944"), D("0.66"))
        assert line_amounts[FEE, "shared"] == (D("0.35997"), D("0.36"))

    assert {
        (line.base_rate, line.effective_percentage) for line in result.lines if line.tariff_id == LEVY
    } == {(D("0.20"), D("50"))}


@pytest.mark.parametrize("itemize_bands", [False, True])
def test_band_lines_share_one_rounding_target(itemize_bands):
    result = price_invoice(
        [BillableReading(ts, DAY, D("1"), is_production=False, reading_resolution=QUARTER_HOUR) for ts in (MORNING, AFTERNOON)],
        consumption_by_ts={MORNING: D("1"), AFTERNOON: D("1")},
        production_by_ts={},
        rates=ResolvedPrices(energy={
            ("grid", MORNING): (EnergyRate(GRID, D("0.034"), HIGH),),
            ("grid", AFTERNOON): (EnergyRate(GRID, D("0.034"), LOW),),
        }),
        tariffs={GRID: TariffTreatment(itemize_bands=itemize_bands)},
    )

    assert result.totals.total_chf == D("0.07")
    assert [(line.period_id, line.unit_price, line.total) for line in result.lines] == (
        [(HIGH, D("0.034"), D("0.04")), (LOW, D("0.034"), D("0.03"))]
        if itemize_bands else [(None, D("0.034"), D("0.07"))]
    )


def test_rate_lookups_receive_each_reading_resolution():
    rates = ResolvedPrices(
        energy={
            ("grid", MORNING): (EnergyRate(GRID, D("0.20"), None),),
            ("local", SWISS_MIDNIGHT): (EnergyRate(LOCAL, D("0.13"), None),),
        },
        feed_in=(EnergyRate(FEED_IN, D("0.08"), None),),
    )
    result = price_invoice(
        [
            BillableReading(MORNING, DAY, D("1"), is_production=False, reading_resolution="hourly"),
            BillableReading(SWISS_MIDNIGHT, DAY, D("3"), is_production=True, reading_resolution="daily"),
        ],
        consumption_by_ts={MORNING: D("1"), SWISS_MIDNIGHT: D("1")},
        production_by_ts={SWISS_MIDNIGHT: D("3")},
        rates=rates,
        tariffs={GRID: TariffTreatment(), LOCAL: TariffTreatment(), FEED_IN: TariffTreatment(is_feed_in=True)},
    )

    assert result.totals.local_sale_feed_in_chf == D("0.08")
    assert result.totals.total_chf == D("-0.09")  # 0.20 grid − 0.13 local − 0.16 export
    assert rates.lookups == [
        ("grid", MORNING, "hourly"),
        ("local", SWISS_MIDNIGHT, "daily"),
        ("feed_in", SWISS_MIDNIGHT, "daily", True),
    ]


def test_unavailable_feed_in_comparison_leaves_local_sale_value_unknown():
    result = price_invoice(
        [BillableReading(MORNING, DAY, D("2"), is_production=True, reading_resolution=QUARTER_HOUR)],
        consumption_by_ts={MORNING: D("2")},
        production_by_ts={MORNING: D("2")},
        rates=ResolvedPrices(energy={("local", MORNING): (EnergyRate(LOCAL, D("0.13"), None),)}, feed_in=None),
        tariffs={LOCAL: TariffTreatment()},
    )
    assert result.totals.local_sale_feed_in_chf is None
    assert result.totals.total_chf == D("-0.26")


@pytest.mark.parametrize(
    "export_error, message",
    [(ValueError("Missing export price"), "Missing export price"), (None, "Required feed-in rate lookup")],
)
@pytest.mark.parametrize("local_sold", [D("0"), D("1")], ids=["export-only", "mixed"])
def test_unavailable_required_export_price_fails_pricing(export_error, message, local_sold):
    with pytest.raises(ValueError, match=message):
        price_invoice(
            [BillableReading(MORNING, DAY, D("2"), is_production=True, reading_resolution=QUARTER_HOUR)],
            consumption_by_ts={MORNING: local_sold},
            production_by_ts={MORNING: D("2")},
            rates=ResolvedPrices(energy={("local", MORNING): ()}, feed_in=None, export_error=export_error),
            tariffs={},
        )


def test_export_with_no_configured_feed_in_tariff_leaves_local_sale_comparison_at_zero():
    result = price_invoice(
        [BillableReading(MORNING, DAY, D("2"), is_production=True, reading_resolution=QUARTER_HOUR)],
        consumption_by_ts={},
        production_by_ts={MORNING: D("2")},
        rates=ResolvedPrices(),
        tariffs={},
    )
    assert result.totals.total_feed_in_kwh == D("2")
    assert result.totals.local_sale_feed_in_chf == D("0.00")
    assert result.lines == []


def test_rejects_both_vat_modes_even_at_zero():
    with pytest.raises(ValueError, match="Specify only one of gross_rate and vat_rate"):
        price_invoice(
            [], consumption_by_ts={}, production_by_ts={}, rates=ResolvedPrices(),
            tariffs={}, gross_rate=D("0"), vat_rate=D("0"),
        )


@pytest.mark.parametrize("rates, vat_base, pass_through, embedded_vat", [
    ({"vat_rate": D("0")}, D("3.00"), D("2.00"), None),
    ({"gross_rate": D("0")}, None, D("0"), D("0.00")),
])
def test_zero_vat_rate_keeps_the_selected_mode(rates, vat_base, pass_through, embedded_vat):
    result = price_invoice(
        [], consumption_by_ts={}, production_by_ts={}, rates=ResolvedPrices(),
        tariffs={}, charges=[ChargeAmount(D("3.00")), ChargeAmount(D("2.00"), pass_through=True)], **rates,
    )
    totals = result.totals
    assert totals.vat_base_chf == vat_base
    assert totals.pass_through_chf == pass_through
    assert totals.embedded_vat_chf == embedded_vat
    assert totals.vat_chf == D("0.00")


def test_repeated_adds_for_one_tariff_accumulate_into_a_single_entry():
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("2"), total=D("0.40"), unit="kWh")
    accumulator.add(tariff_id=LOCAL, quantity=D("3"), total=D("0.60"), unit="kWh")

    entry, = list(accumulator)
    assert entry.quantity == D("5")
    assert entry.total == D("1.00")


def test_buckets_keep_a_charge_and_a_credit_apart():
    """A bidirectional participant is billed and credited under one tariff."""
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("6"), total=D("0.78"), unit="kWh")
    accumulator.add(tariff_id=LOCAL, quantity=D("3"), total=D("-0.39"), unit="kWh",
                    bucket="producer_credit")

    assert len(accumulator) == 2
    assert [entry.total for entry in accumulator] == [D("0.78"), D("-0.39")]


def test_different_tariffs_never_share_an_entry():
    accumulator = ItemAccumulator()

    for tariff_id in (LOCAL, GRID):
        accumulator.add(tariff_id=tariff_id,
                        quantity=D("1"), total=D("0.2"), unit="kWh")

    assert len(accumulator) == 2


def test_entries_come_back_in_first_seen_order():
    """The invoice's stable sort preserves this order for ties."""
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=GRID, quantity=D("1"), total=D("1"), unit="kWh")
    accumulator.add(tariff_id=LOCAL, quantity=D("1"), total=D("2"), unit="kWh")
    accumulator.add(tariff_id=GRID, quantity=D("1"), total=D("3"), unit="kWh")

    assert [entry.tariff_id for entry in accumulator] == [GRID, LOCAL]


def test_a_wholly_empty_add_is_dropped():
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("0"), total=D("0"), unit="kWh")

    assert len(accumulator) == 0


def test_a_zero_quantity_carrying_a_total_is_kept():
    """A fee can be charged without a metered quantity behind it."""
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("0"), total=D("5"), unit="month")

    assert len(accumulator) == 1


def test_base_total_accumulates_only_when_supplied():
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("2"), total=D("0.1"), unit="kWh",
                    base_total=D("0.4"))
    accumulator.add(tariff_id=LOCAL, quantity=D("2"), total=D("0.1"), unit="kWh")

    entry, = list(accumulator)
    assert entry.base_total == D("0.4")
    assert entry.quantity == D("4")


def test_a_zero_base_records_no_sign():
    """A zero contribution must not turn a positive base into a mixed-sign blend."""
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("2"), total=D("0.1"), unit="kWh",
                    base_total=D("0.4"))
    accumulator.add(tariff_id=LOCAL, quantity=D("2"), total=D("0"), unit="kWh",
                    base_total=D("0"))

    entry, = list(accumulator)
    assert entry.base_signs == {True}


def test_the_unit_of_the_first_add_wins():
    accumulator = ItemAccumulator()

    accumulator.add(tariff_id=LOCAL, quantity=D("1"), total=D("1"), unit="kWh")
    accumulator.add(tariff_id=LOCAL, quantity=D("1"), total=D("1"), unit="month")

    entry, = list(accumulator)
    assert entry.unit == "kWh"
