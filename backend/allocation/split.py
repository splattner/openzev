"""Local-pool allocation arithmetic, shared by every consumer.

How a community's solar output is divided between its members at a single
timestamp. Pure arithmetic, deliberately free of the ORM: this is the part of
the billing and charting code that decides who pays for what, and it must be
readable and testable without building a metering fixture.

Used by the billing engine, invoice PDFs, dashboards, annual statements, and
the feasibility calculator. Any formula change happens here and nowhere else.
"""

from decimal import Decimal
from typing import NamedTuple

from allocation.errors import InvalidAllocationInputError


class ConsumptionSplit(NamedTuple):
    local_kwh: Decimal
    grid_kwh: Decimal


class ProductionSplit(NamedTuple):
    local_sold_kwh: Decimal
    exported_kwh: Decimal


def _require_non_negative(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be a Decimal, got {type(value).__name__}")
    if value < 0:
        raise InvalidAllocationInputError(f"{name} must be non-negative, got {value}")


def split_consumption(
    participant_kwh: Decimal,
    zev_consumption_kwh: Decimal,
    zev_production_kwh: Decimal,
) -> ConsumptionSplit:
    """Split an interval's consumption into local and grid energy.

    The local pool is the smaller of production and consumption. Each member
    gets their fraction of demand from that pool and the rest from the grid.
    Both totals include unassigned meters (ADR 0013). Omitting those meters
    would distort the pool and each member's share.

    Inputs must be non-negative Decimals. A member's demand above total demand
    signals inconsistent readings and raises ``InvalidAllocationInputError``.
    """
    _require_non_negative(participant_kwh, "participant_kwh")
    _require_non_negative(zev_consumption_kwh, "zev_consumption_kwh")
    _require_non_negative(zev_production_kwh, "zev_production_kwh")
    if participant_kwh > zev_consumption_kwh:
        raise InvalidAllocationInputError(
            "participant_kwh "
            f"({participant_kwh}) exceeds zev_consumption_kwh ({zev_consumption_kwh})"
        )
    local_pool = min(zev_production_kwh, zev_consumption_kwh)
    if zev_consumption_kwh > 0 and local_pool > 0:
        participant_share = participant_kwh / zev_consumption_kwh
        local_kwh = local_pool * participant_share
    else:
        local_kwh = Decimal("0")
    return ConsumptionSplit(local_kwh, participant_kwh - local_kwh)


def split_production(
    produced_kwh: Decimal,
    zev_production_kwh: Decimal,
    zev_consumption_kwh: Decimal,
) -> ProductionSplit:
    """Split production into local sales and exports for one interval.

    A producer supplying 30% of the energy receives 30% of each pool. Use
    physical totals including unassigned meters (ADR 0013). Inputs must be
    non-negative Decimals and production cannot exceed the community total.
    """
    _require_non_negative(produced_kwh, "produced_kwh")
    _require_non_negative(zev_production_kwh, "zev_production_kwh")
    _require_non_negative(zev_consumption_kwh, "zev_consumption_kwh")
    if produced_kwh > zev_production_kwh:
        raise InvalidAllocationInputError(
            f"produced_kwh ({produced_kwh}) exceeds zev_production_kwh ({zev_production_kwh})"
        )
    if zev_production_kwh <= 0:
        return ProductionSplit(Decimal("0"), Decimal("0"))
    local_pool = min(zev_production_kwh, zev_consumption_kwh)
    export_pool = max(zev_production_kwh - zev_consumption_kwh, Decimal("0"))
    producer_share = produced_kwh / zev_production_kwh
    return ProductionSplit(local_pool * producer_share, export_pool * producer_share)


def local_pool_kwh(produced_kwh: Decimal, consumed_kwh: Decimal) -> Decimal:
    """The kWh the community both produced and consumed at one timestamp."""
    _require_non_negative(produced_kwh, "produced_kwh")
    _require_non_negative(consumed_kwh, "consumed_kwh")
    return min(produced_kwh, consumed_kwh)


def proportional_share(
    pool_kwh: Decimal,
    participant_kwh: Decimal,
    total_kwh: Decimal,
) -> Decimal:
    """Allocate annual self-consumption by demand for the feasibility calculator.

    Inputs must be non-negative Decimals. An empty pool or zero total demand
    returns zero. Otherwise the participant's demand cannot exceed the total.
    """
    _require_non_negative(pool_kwh, "pool_kwh")
    _require_non_negative(participant_kwh, "participant_kwh")
    _require_non_negative(total_kwh, "total_kwh")
    if total_kwh <= 0 or pool_kwh <= 0:
        return Decimal("0")
    if participant_kwh > total_kwh:
        raise InvalidAllocationInputError(
            f"participant_kwh ({participant_kwh}) exceeds total_kwh ({total_kwh})"
        )
    return pool_kwh * (participant_kwh / total_kwh)
