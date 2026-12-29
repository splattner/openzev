"""Offline synthetic rehearsal. Run with python -m tariffs.dynamic.testdata.market_prices."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import cycle

from ..bfe_market_price import ZURICH, MarketInterval, quarter_points

# 2027 Zurich quarter bounds in UTC, independent of the importer.
BOUNDARIES = (
    datetime(2026, 12, 31, 23, tzinfo=UTC),
    datetime(2027, 3, 31, 22, tzinfo=UTC),
    datetime(2027, 6, 30, 22, tzinfo=UTC),
    datetime(2027, 9, 30, 22, tzinfo=UTC),
    datetime(2027, 12, 31, 23, tzinfo=UTC),
)


def synthetic_quarter(quarter: int) -> list[MarketInterval]:
    """Synthetic CHF/MWh prices for 2027."""
    if type(quarter) is not int or quarter not in range(1, 5):
        raise ValueError("Choose a 2027 quarter from 1 to 4.")
    prices = cycle((Decimal("-38.75"), Decimal("0"), Decimal("23.50"), Decimal("91.20")))
    start = BOUNDARIES[quarter - 1]
    rows = []
    while start < BOUNDARIES[quarter]:
        end = start + timedelta(minutes=15)
        rows.append(MarketInterval(start, end, next(prices), "CHF/MWh"))
        start = end
    return rows


def main():
    print("SYNTHETIC 2027 market prices. Offline, no storage or billing.")
    for quarter in range(1, 5):
        points = quarter_points(year=2027, quarter=quarter, intervals=synthetic_quarter(quarter))
        days = Counter(point.valid_from.astimezone(ZURICH).date() for point in points)
        prices = [point.price_chf_per_kwh for point in points]
        print(
            f"Q{quarter}  [{points[0].valid_from.isoformat()}, {points[-1].valid_to.isoformat()})  "
            f"{len(points)} intervals, {min(prices)} to {max(prices)} CHF/kWh, {prices.count(0)} zeros"
        )
        for day, count in days.items():
            if count != 96:
                print(f"  {day} Europe/Zurich  {count} intervals")


if __name__ == "__main__":
    main()
