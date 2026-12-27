"""Validate one decoded Swiss day-ahead quarter.

The decoder supplies UTC instants, original Decimal values and explicit units.
CHF/MWh awaits BFE confirmation (feed-in premium spec §5.1).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, Inexact, InvalidOperation
from zoneinfo import ZoneInfo

from .vse_v1 import DynamicTariffResponseError, PricePoint

ZURICH = ZoneInfo("Europe/Zurich")
STEP = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class MarketInterval:
    valid_from: datetime
    valid_to: datetime
    price: Decimal
    unit: str


def quarter_window(year: int, quarter: int) -> tuple[datetime, datetime]:
    """Return the half-open UTC bounds of a Zurich calendar quarter."""
    if type(year) is not int or not 2027 <= year <= 9998 or type(quarter) is not int or not 1 <= quarter <= 4:
        raise DynamicTariffResponseError("Invalid market-price quarter.", code="bfe_market_coverage")
    first = datetime(year, 3 * quarter - 2, 1, tzinfo=ZURICH)
    after = datetime(year + 1, 1, 1, tzinfo=ZURICH) if quarter == 4 else first.replace(month=first.month + 3)
    return first.astimezone(UTC), after.astimezone(UTC)


def _price(row: MarketInterval, context: Context) -> Decimal:
    if row.unit != "CHF/MWh" or not isinstance(row.price, Decimal) or not row.price.is_finite():
        raise DynamicTariffResponseError(
            f"Expected a finite decimal price in CHF/MWh at {row.valid_from.isoformat()}.",
            code="bfe_market_price_invalid",
        )
    # DecimalField(8, 5) in CHF/kWh fits two decimals in CHF/MWh.
    # Trap lost digits before scaling, independent of caller precision.
    try:
        exact = row.price.quantize(Decimal("0.01"), context=context)
    except (Inexact, InvalidOperation):
        raise DynamicTariffResponseError(
            f"Market price at {row.valid_from.isoformat()} cannot be stored exactly in CHF/kWh.",
            code="bfe_market_price_invalid",
        ) from None
    return exact.scaleb(-3, context=context)


def quarter_points(*, year: int, quarter: int, intervals: Iterable[MarketInterval]) -> list[PricePoint]:
    """Require exactly one price per UTC quarter-hour of one Zurich quarter."""
    first, after = quarter_window(year, quarter)
    context = Context(prec=8, traps=[Inexact, InvalidOperation])
    points = {}
    for index, row in enumerate(intervals, start=1):
        if not isinstance(row, MarketInterval) or any(
            not isinstance(ts, datetime) or ts.tzinfo is not UTC for ts in (row.valid_from, row.valid_to)
        ):
            raise DynamicTariffResponseError(
                f"Market interval {index} needs UTC bounds.", code="bfe_market_coverage",
            )
        start, end = row.valid_from, row.valid_to
        if not first <= start < after or (start - first) % STEP or end - start != STEP:
            raise DynamicTariffResponseError(
                f"Market interval {index} is outside the quarter or off the 15-minute grid.",
                code="bfe_market_coverage",
            )
        if start in points:
            raise DynamicTariffResponseError(
                f"Duplicate market interval at {start.isoformat()}.", code="bfe_market_coverage",
            )
        points[start] = PricePoint(start, end, _price(row, context))

    ordered = []
    cursor = first
    while cursor < after:
        if cursor not in points:
            raise DynamicTariffResponseError(
                f"Missing market interval at {cursor.isoformat()}.", code="bfe_market_coverage",
            )
        ordered.append(points[cursor])
        cursor += STEP
    return ordered
