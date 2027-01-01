"""Price one invoice from billable readings and charges. Look up rates on demand."""

from collections.abc import Iterable, Mapping, Set as AbstractSet
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple, Protocol
from uuid import UUID

from tariffs.local_limits import limit_local_price
from allocation.split import split_consumption, split_production

from .rounding import rounding_difference

ZERO = Decimal("0")
CENT = Decimal("0.01")
KWH_QUANT = Decimal("0.0001")
UNIT_PRICE_QUANT = Decimal("0.00001")
LOCAL = "local"
GRID = "grid"


class BillableReading(NamedTuple):
    timestamp: datetime
    day: date
    energy_kwh: Decimal
    is_production: bool
    reading_resolution: str
    # None for personal assignments. Community assignments can have a zero share.
    community_share: Decimal | None = None
    # Identifies a personal meter within a civil day for replay. Pricing ignores it.
    assignment_id: UUID | None = None


class FixedFee(NamedTuple):
    tariff_id: UUID
    quantity: Decimal
    total: Decimal
    bucket: str = "default"


class ChargeAmount(NamedTuple):
    total_chf: Decimal
    pass_through: bool = False


class TariffTreatment(NamedTuple):
    bears_input_vat: bool = False
    is_percentage: bool = False
    itemize_bands: bool = False
    is_feed_in: bool = False


class EnergyRate(NamedTuple):
    tariff_id: UUID
    price: Decimal
    period_id: UUID | None


class SupplyDemandRate(NamedTuple):
    tariff_id: UUID
    feed_in: Decimal
    grid: Decimal
    floor: bool
    cap: Decimal | None

    def resolve(self, consumption: Decimal, production: Decimal) -> EnergyRate:
        weight = consumption / (consumption + production)
        price = min(self.grid, self.feed_in) + weight * abs(self.grid - self.feed_in)
        return EnergyRate(self.tariff_id, limit_local_price(price, self.grid, self.floor, self.cap), None)


class LocalTrade(NamedTuple):
    rate: SupplyDemandRate
    reading: BillableReading
    bucket: str
    consumption: Decimal
    production: Decimal


class PercentageRate(NamedTuple):
    tariff_id: UUID
    effective_price: Decimal
    grid_base: Decimal
    period_id: UUID | None


class FeedInRates(NamedTuple):
    energy: tuple[EnergyRate, ...]
    percentage: tuple[PercentageRate, ...]
    benchmark: Decimal | None


class ResolvedRates(Protocol):
    def rates(
        self, energy_type: str, ts: datetime, day: date, *, reading_resolution: str,
    ) -> tuple[tuple[EnergyRate | SupplyDemandRate, ...], tuple[PercentageRate, ...]]: ...

    def feed_in_rates(
        self, ts: datetime, day: date, *, reading_resolution: str, required: bool,
    ) -> FeedInRates | None:
        """Raise for a required price gap or return None for an unavailable comparison."""
        ...


class PricedLine(NamedTuple):
    tariff_id: UUID
    quantity: Decimal
    unit: str
    unit_price: Decimal
    total: Decimal
    base_rate: Decimal | None
    bucket: str
    period_id: UUID | None
    effective_percentage: Decimal | None


class InvoiceTotals(NamedTuple):
    total_local_kwh: Decimal
    total_grid_kwh: Decimal
    total_feed_in_kwh: Decimal
    total_local_sold_kwh: Decimal
    local_sale_chf: Decimal
    local_sale_feed_in_chf: Decimal | None
    subtotal_chf: Decimal
    vat_rate: Decimal
    vat_base_chf: Decimal | None
    pass_through_chf: Decimal
    vat_chf: Decimal
    embedded_vat_chf: Decimal | None
    rounding_chf: Decimal
    total_chf: Decimal


class PricedInvoice(NamedTuple):
    lines: list[PricedLine]
    totals: InvoiceTotals
    trades: list[LocalTrade]


@dataclass(slots=True)
class _Entry:
    tariff_id: UUID
    bucket: str
    period_id: UUID | None
    unit: str
    quantity: Decimal = ZERO
    total: Decimal = ZERO
    base_total: Decimal = ZERO
    base_signs: set[bool] = field(default_factory=set)


class ItemAccumulator:
    """Accumulate by tariff and bucket, optionally by band, in first-seen order."""

    def __init__(self, *, banded_tariff_ids: AbstractSet[UUID] = frozenset()):
        self.trades: list[LocalTrade] = []
        self._entries: dict[tuple[UUID, str, UUID | None], _Entry] = {}
        self._banded_tariff_ids = banded_tariff_ids

    def add(
        self,
        *,
        tariff_id: UUID,
        quantity: Decimal,
        total: Decimal,
        unit: str,
        base_total: Decimal | None = None,
        bucket: str = "default",
        period_id: UUID | None = None,
    ) -> None:
        if quantity == 0 and total == 0:
            return
        if period_id is not None and tariff_id not in self._banded_tariff_ids:
            period_id = None
        key = (tariff_id, bucket, period_id)
        entry = self._entries.get(key)
        if entry is None:
            entry = self._entries[key] = _Entry(tariff_id, bucket, period_id, unit)
        entry.quantity += quantity
        entry.total += total
        if base_total is not None:
            entry.base_total += base_total
            if base_total:
                entry.base_signs.add(base_total > 0)

    def __iter__(self):
        return iter(self._entries.values())

    def __len__(self) -> int:
        return len(self._entries)


def _round_to_group_total(raw_totals: list[Decimal], target: Decimal) -> list[Decimal]:
    """Round lines to cents and reconcile to the group target.

    Rank by absolute rounding error, then line magnitude and input order.
    """
    quantized = [total.quantize(CENT, rounding=ROUND_HALF_UP) for total in raw_totals]
    drift = target - sum(quantized)
    if drift == 0 or not quantized:
        return quantized

    step = CENT if drift > 0 else -CENT
    order = sorted(
        range(len(raw_totals)),
        key=lambda i: (-abs(raw_totals[i] - quantized[i]), -abs(raw_totals[i]), i),
    )
    centimes = int((abs(drift) / CENT).to_integral_value(rounding=ROUND_HALF_UP))
    for position in range(centimes):
        quantized[order[position % len(order)]] += step
    return quantized


# Local-sale credits stay outside the VAT base (#957, tariffs spec §4.8).
PRODUCER_CREDIT_BUCKETS = frozenset({"producer_credit", "shared_producer_credit"})


def _priced_line(entry: _Entry, raw_total: Decimal, total: Decimal, treatment: TariffTreatment) -> PricedLine:
    # Group rounding changes the line total, never the band's unit price.
    quantity = entry.quantity
    unit_price = (raw_total / quantity).quantize(UNIT_PRICE_QUANT, rounding=ROUND_HALF_UP) if quantity else ZERO
    base_rate = None
    if quantity and entry.base_total:
        base_rate = (entry.base_total / quantity).quantize(UNIT_PRICE_QUANT, rounding=ROUND_HALF_UP)

    # Use the magnitude before grossing and omit blends for mixed-sign bases.
    percentage = None
    if treatment.is_percentage and entry.base_total and len(entry.base_signs) < 2:
        percentage = (abs(entry.total / entry.base_total) * 100).quantize(CENT, rounding=ROUND_HALF_UP)

    return PricedLine(
        tariff_id=entry.tariff_id,
        quantity=quantity.quantize(KWH_QUANT, rounding=ROUND_HALF_UP),
        unit=entry.unit,
        unit_price=unit_price,
        total=total,
        base_rate=base_rate,
        bucket=entry.bucket,
        period_id=entry.period_id,
        effective_percentage=percentage,
    )


def _build_item_payloads(
    accumulator: ItemAccumulator,
    tariffs: Mapping[UUID, TariffTreatment],
    *,
    gross_rate: Decimal,
) -> tuple[list[PricedLine], Decimal, Decimal]:
    """Round each tariff and bucket as a group, then distribute cents across bands."""
    groups: dict[tuple[UUID, str], list[_Entry]] = {}
    for entry in accumulator:
        if entry.quantity or entry.total:
            groups.setdefault((entry.tariff_id, entry.bucket), []).append(entry)

    lines = []
    subtotal = embedded_vat = ZERO
    for (tariff_id, _bucket), entries in groups.items():
        treatment = tariffs[tariff_id]
        gross_up = treatment.bears_input_vat and gross_rate != ZERO
        raw_totals = [
            entry.total * (1 + gross_rate) if gross_up and entry.total > 0 else entry.total
            for entry in entries
        ]
        group_total = sum(raw_totals).quantize(CENT, rounding=ROUND_HALF_UP)
        subtotal += group_total
        line_totals = _round_to_group_total(raw_totals, group_total)
        for entry, raw_total, total in zip(entries, raw_totals, line_totals):
            if gross_up and entry.total > 0:
                net = (total / (1 + gross_rate)).quantize(CENT, rounding=ROUND_HALF_UP)
                embedded_vat += total - net
            lines.append(_priced_line(entry, raw_total, total, treatment))

    return lines, subtotal.quantize(CENT), embedded_vat.quantize(CENT)


def _price_energy(
    acc: ItemAccumulator, rates: ResolvedRates, reading: BillableReading, energy_type: str, quantity: Decimal,
    consumption: Decimal, production: Decimal,
) -> None:
    energy, percentage = rates.rates(
        energy_type, reading.timestamp, reading.day, reading_resolution=reading.reading_resolution,
    )
    shared = reading.community_share is not None
    if reading.is_production:
        bucket = "shared_producer_credit" if shared else "producer_credit"
    else:
        bucket = "shared" if shared else "default"
    if energy_type == LOCAL:
        resolved = []
        for rate in energy:
            if isinstance(rate, SupplyDemandRate):
                acc.trades.append(LocalTrade(rate, reading, bucket, consumption, production))
                rate = rate.resolve(consumption, production)
            resolved.append(rate)
        energy = tuple(resolved)
    signed_quantity = -quantity if reading.is_production else quantity
    _add_rates(acc, energy, percentage, quantity, signed_quantity, bucket)


def _add_rates(
    acc: ItemAccumulator, energy: tuple[EnergyRate, ...], percentage: tuple[PercentageRate, ...],
    quantity: Decimal, signed_quantity: Decimal, bucket: str,
) -> None:
    for rate in energy:
        acc.add(
            tariff_id=rate.tariff_id, quantity=quantity, total=signed_quantity * rate.price,
            unit="kWh", bucket=bucket, period_id=rate.period_id,
        )
    for rate in percentage:
        acc.add(
            tariff_id=rate.tariff_id, quantity=quantity, total=signed_quantity * rate.effective_price,
            unit="kWh", bucket=bucket, period_id=rate.period_id,
            # Keep the grid base's sign for charges and credits.
            base_total=quantity * rate.grid_base,
        )


@dataclass
class _EnergyTotals:
    local: Decimal = ZERO
    grid: Decimal = ZERO
    exported: Decimal = ZERO
    local_sold: Decimal = ZERO
    local_sale_feed_in: Decimal | None = ZERO


def _price_production(
    acc: ItemAccumulator, rates: ResolvedRates, reading: BillableReading,
    local_sold: Decimal, exported: Decimal, totals: _EnergyTotals, consumption: Decimal, production: Decimal,
) -> None:
    """Credit production and track what local sales would have earned as exports."""
    totals.local_sold += local_sold
    totals.exported += exported
    if local_sold > 0:
        _price_energy(acc, rates, reading, LOCAL, local_sold, consumption, production)

    compare = local_sold > 0 and totals.local_sale_feed_in is not None
    if exported <= 0 and not compare:
        return

    # A mixed reading needs the export rate for both the credit and the comparison.
    feed_in = rates.feed_in_rates(
        reading.timestamp, reading.day, reading_resolution=reading.reading_resolution, required=exported > 0,
    )
    if exported > 0:
        if feed_in is None:
            raise ValueError("Required feed-in rate lookup returned no result.")
        bucket = "shared" if reading.community_share is not None else "default"
        _add_rates(acc, feed_in.energy, feed_in.percentage, exported, -exported, bucket)

    if compare:
        if feed_in is not None and feed_in.benchmark is not None:
            totals.local_sale_feed_in += local_sold * feed_in.benchmark
        else:
            totals.local_sale_feed_in = None


def _price_readings(
    accumulator: ItemAccumulator, readings: Iterable[BillableReading], rates: ResolvedRates,
    consumption_by_ts: Mapping[datetime, Decimal], production_by_ts: Mapping[datetime, Decimal],
) -> _EnergyTotals:
    totals = _EnergyTotals()
    for reading in readings:
        consumption = consumption_by_ts.get(reading.timestamp, ZERO)
        production = production_by_ts.get(reading.timestamp, ZERO)
        share = reading.community_share
        if reading.is_production:
            local_sold, exported = split_production(reading.energy_kwh, production, consumption)
            if share is not None:
                local_sold *= share
                exported *= share
            _price_production(accumulator, rates, reading, local_sold, exported, totals, consumption, production)
        else:
            local, grid = split_consumption(reading.energy_kwh, consumption, production)
            if share is not None:
                local *= share
                grid *= share
            totals.local += local
            totals.grid += grid
            for energy_type, quantity in ((LOCAL, local), (GRID, grid)):
                if quantity > 0:
                    _price_energy(accumulator, rates, reading, energy_type, quantity, consumption, production)
    return totals


def price_invoice(
    readings: Iterable[BillableReading],
    *,
    consumption_by_ts: Mapping[datetime, Decimal],
    production_by_ts: Mapping[datetime, Decimal],
    rates: ResolvedRates,
    tariffs: Mapping[UUID, TariffTreatment],
    fixed_fees: Iterable[FixedFee] = (),
    charges: Iterable[ChargeAmount] = (),
    gross_rate: Decimal | None = None,
    vat_rate: Decimal | None = None,
    rounding_step: Decimal | None = None,
) -> PricedInvoice:
    """Calculate tariff lines and invoice totals, before applying credits or payments.

    Reading order breaks rounding ties. A missing feed-in price makes the
    local-sale comparison unknown. Exports earn no credit without a tariff,
    but a price gap in an active dynamic tariff blocks billing an export.

    Set gross_rate for inclusive VAT or vat_rate for registered VAT.
    None disables a mode, while zero selects it.
    """
    if gross_rate is not None and vat_rate is not None:
        raise ValueError("Specify only one of gross_rate and vat_rate.")

    accumulator = ItemAccumulator(banded_tariff_ids={
        tariff_id for tariff_id, treatment in tariffs.items() if treatment.itemize_bands
    })
    energy = _price_readings(accumulator, readings, rates, consumption_by_ts, production_by_ts)
    for fee in fixed_fees:
        accumulator.add(tariff_id=fee.tariff_id, quantity=fee.quantity, total=fee.total, unit="month", bucket=fee.bucket)
    lines, subtotal, embedded_vat = _build_item_payloads(accumulator, tariffs, gross_rate=gross_rate or ZERO)

    # Read apportioned charges only after pricing all readings and fees.
    pass_through_chf = ZERO
    for charge in charges:
        subtotal += charge.total_chf
        if charge.pass_through:
            pass_through_chf += charge.total_chf
    producer_credit_chf = sum((line.total for line in lines if line.bucket in PRODUCER_CREDIT_BUCKETS), ZERO)
    vat_base = None
    vat = Decimal("0.00")
    if vat_rate is not None:
        # Exclude signed export totals, including charges for negative prices.
        feed_in_chf = sum((line.total for line in lines if tariffs[line.tariff_id].is_feed_in), ZERO)
        vat_base = subtotal - producer_credit_chf - feed_in_chf - pass_through_chf
        vat = (vat_base * vat_rate).quantize(CENT, rounding=ROUND_HALF_UP)
    rounding = rounding_difference(subtotal + vat, rounding_step)

    return PricedInvoice(lines, InvoiceTotals(
        total_local_kwh=energy.local.quantize(KWH_QUANT, rounding=ROUND_HALF_UP),
        total_grid_kwh=energy.grid.quantize(KWH_QUANT, rounding=ROUND_HALF_UP),
        total_feed_in_kwh=energy.exported.quantize(KWH_QUANT, rounding=ROUND_HALF_UP),
        total_local_sold_kwh=energy.local_sold.quantize(KWH_QUANT, rounding=ROUND_HALF_UP),
        local_sale_chf=ZERO - producer_credit_chf,
        local_sale_feed_in_chf=(
            None if energy.local_sale_feed_in is None
            else energy.local_sale_feed_in.quantize(CENT, rounding=ROUND_HALF_UP)
        ),
        subtotal_chf=subtotal,
        vat_rate=vat_rate if vat_rate is not None else ZERO,
        vat_base_chf=vat_base,
        pass_through_chf=pass_through_chf if vat_rate is not None else ZERO,
        vat_chf=vat,
        embedded_vat_chf=embedded_vat if gross_rate is not None else None,
        rounding_chf=rounding,
        total_chf=subtotal + vat + rounding,
    ), accumulator.trades)
