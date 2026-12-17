"""Synthetic VSE v1 feed-in responses, without operator price data."""

from datetime import datetime, timedelta, timezone


def feed_in_day(*, quarter_hourly: bool) -> dict:
    """One Zurich day in UTC, with a new price every hour or every quarter-hour."""
    first = datetime(2026, 9, 10, 22, tzinfo=timezone.utc)
    step = timedelta(minutes=15)
    prices = []
    for index in range(96):
        start = first + index * step
        # Use integer ticks so every price has at most five decimal places.
        value = (14700 - 315 * index) / 100000 if quarter_hourly else (180 - 5 * (index // 4)) / 1000
        prices.append({
            "start_timestamp": start.isoformat().replace("+00:00", "Z"),
            "end_timestamp": (start + step).isoformat().replace("+00:00", "Z"),
            "feed_in": [{"unit": "CHF_kWh", "value": value}],
        })
    return {"publication_timestamp": "2026-09-10T15:00:00Z", "prices": prices}
