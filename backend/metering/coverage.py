"""Coverage of accepted readings on Swiss civil days (ADR 0026)."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from uuid import UUID

from django.db import connection
from django.db.models import Count, Max, Min, Q
from django.db.models.functions import TruncDate

from allocation.validity import business_tz, day_length, period_window

from .models import MeterReading, ReadingDirection, ReadingResolution


@dataclass
class ReadingDays:
    counts: dict[date, int] = field(default_factory=dict)
    partial: set[date] = field(default_factory=set)


def _daily_counts(mp_ids, first, last):
    if connection.vendor == "postgresql":
        # Keep the indexed timestamp range bounded by consecutive Swiss midnights.
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT r.mp, g.day::date, hit.*
                FROM unnest(%(mps)s::uuid[]) AS r(mp)
                CROSS JOIN generate_series(%(first)s::timestamp, %(last)s::timestamp, interval '1 day') AS g(day)
                CROSS JOIN LATERAL (
                    SELECT count(*), count(DISTINCT timestamp), count(*) FILTER (WHERE direction = %(incoming)s),
                           min(resolution), max(resolution)
                    FROM {connection.ops.quote_name(MeterReading._meta.db_table)} m
                    WHERE m.metering_point_id = r.mp
                      AND m.timestamp >= g.day AT TIME ZONE %(tz)s
                      AND m.timestamp < (g.day + interval '1 day') AT TIME ZONE %(tz)s
                    HAVING count(*) > 0
                ) AS hit
                """,
                {
                    "mps": [str(mp) for mp in mp_ids], "first": first, "last": last,
                    "tz": business_tz().key, "incoming": ReadingDirection.IN,
                },
            )
            yield from cursor
        return

    start, end = period_window(first, last)
    yield from (
        MeterReading.objects.filter(metering_point_id__in=mp_ids, timestamp__gte=start, timestamp__lt=end)
        .annotate(day=TruncDate("timestamp", tzinfo=business_tz()))
        .values_list("metering_point_id", "day")
        .annotate(
            rows=Count("*"), instants=Count("timestamp", distinct=True),
            incoming=Count("direction", filter=Q(direction=ReadingDirection.IN)),
            low=Min("resolution"), high=Max("resolution"),
        )
        .order_by()
    )


def reading_days(mp_ids, first: date, last: date) -> dict[UUID, ReadingDays]:
    """Return reading counts and partial dates per meter, by Swiss civil day."""
    if not mp_ids:
        return {}
    result: dict[UUID, ReadingDays] = {}
    expected_by_day = {}
    for mp_id, day, rows, instants, incoming, low, high in _daily_counts(mp_ids, first, last):
        if mp_id not in result:
            result[mp_id] = ReadingDays()
        days = result[mp_id]
        days.counts[day] = rows
        if day not in expected_by_day:
            hours = day_length(day) // timedelta(hours=1)
            expected_by_day[day] = {
                ReadingResolution.FIFTEEN_MIN: 4 * hours,
                ReadingResolution.HOURLY: hours,
                ReadingResolution.DAILY: 1,
            }
        expected = expected_by_day[day].get(low)
        # Signed CSV can alternate direction. Only a shared instant indicates two streams.
        slots = instants if rows == instants else min(incoming, rows - incoming)
        if low != high or expected is None or slots < expected:
            days.partial.add(day)
    return result
