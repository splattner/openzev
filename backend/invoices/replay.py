"""Read-only replay of metered purchases. Never enter the generation workflow."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from tariffs.models import DERIVED_LOCAL_MODES, ENERGY_BILLING_MODES, EnergyType, Tariff
from tariffs.pricing import is_active_during
from zev.models import Participant

from . import engine
from .pricing import BillableReading, PricedInvoice, TariffTreatment, price_invoice


class MissingRate(ValueError):
    """A hypothetical purchase would be unpriced."""


class _ConsumptionRates(engine.TariffResolver):
    def rates(self, energy_type, ts, day, *, reading_resolution):
        energy, percentage = super().rates(energy_type, ts, day, reading_resolution=reading_resolution)
        if not percentage and not self.has_energy_price(energy_type, ts, day):
            # The resolver omits 0% lines from its result. They still set a price.
            if not any(self._band(t, ts) for t in self.percentage(energy_type, day)):
                raise MissingRate
        return energy, percentage


@dataclass
class ConsumptionReplay:
    readings: list[BillableReading]
    consumption: dict[datetime, Decimal]
    production: dict[datetime, Decimal]
    rates: engine.TariffResolver
    treatments: dict[UUID, TariffTreatment]
    gross_rate: Decimal | None
    vat_rate: Decimal | None
    covered_days: frozenset[date] = frozenset()

    def price(self, extra_local_pct: int = 0) -> PricedInvoice:
        production = self.production
        if extra_local_pct:
            # Pricing only consults the timestamps being replayed. The shared
            # split caps physical production plus the extra share at demand.
            fraction = Decimal(extra_local_pct) / 100
            production = {
                row.timestamp: self.production.get(row.timestamp, Decimal(0))
                + self.consumption.get(row.timestamp, Decimal(0)) * fraction
                for row in self.readings
            }
        return price_invoice(
            self.readings, consumption_by_ts=self.consumption, production_by_ts=production,
            rates=self.rates, tariffs=self.treatments, gross_rate=self.gross_rate, vat_rate=self.vat_rate,
        )


def consumption_replay(participant: Participant, start: date, end: date) -> dict[date, ConsumptionReplay]:
    """Share readings and dynamic series across monthly purchase comparisons."""
    zev = participant.zev
    tariffs = [
        tariff for tariff in Tariff.objects.filter(
            zev=zev, billing_mode__in=ENERGY_BILLING_MODES,
        ).select_related("dynamic_source", "rmp_source").prefetch_related("periods")
        if is_active_during(tariff, start, end)
    ]
    # An export-only source must not block a purchase simulation.
    fixed = [t for t in tariffs if t.billing_mode in DERIVED_LOCAL_MODES]
    tariffs = [
        t for t in tariffs if t.energy_type != EnergyType.FEED_IN or any(
            t.is_feed_in_reference_for(f) and is_active_during(t, max(start, f.valid_from), min(end, f.valid_to or end))
            for f in fixed
        )
    ]
    reports = engine._validate_billing_readings(zev, start, end, [t for t in tariffs if t.dynamic_source_id], tariffs)
    context = engine.InvoiceGenerationContext.build(zev, start, end)
    period = engine._gather_period_readings(participant, start, end, context)
    purchases = period._replace(
        participant_production=period.participant_production.none(),
        community_production=period.community_production.none(),
    )
    months = defaultdict(list)
    for row in engine._billable_readings(participant, purchases, engine._ReadingGaps()):
        months[row.day.replace(day=1)].append(row)

    covered_days = frozenset(reports)
    replay = {}
    for month, _, last in engine.months_between(start, end):
        if month not in months:
            continue
        rates, treatments, gross, vat = engine.pricing_inputs(zev, last, tariffs, context, resolver=_ConsumptionRates)
        replay[month] = ConsumptionReplay(
            covered_days=covered_days, readings=months[month], consumption=period.zev_consumption_by_ts, production=period.zev_production_by_ts,
            rates=rates, treatments=treatments, gross_rate=gross, vat_rate=vat,
        )
    return replay
