"""Civil-date validity windows and conversions between dates and instants.

Model validation can import these helpers without loading the application
models used by ``allocation.read_model``.

Timestamps are stored as UTC instants; every calendar question — which day,
hour, weekday or month a reading belongs to, where a billing period starts —
is answered in the business timezone, ``settings.TIME_ZONE``
(Europe/Zurich). This module is the one place that converts between the two
(ADR 0026). A civil day runs from local midnight to the next local midnight,
so it is 23, 24 or 25 hours long: never add ``timedelta(days=1)`` to an
instant to reach the next day.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import cache
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.db.models.lookups import LessThanOrEqual


def date_in_window(day: date, start: date, end: date | None) -> bool:
    return start <= day and (end is None or day <= end)


def date_windows_overlap(start: date, end: date | None, other_start: date, other_end: date | None) -> bool:
    latest_start = max(start, other_start)
    return (end is None or latest_start <= end) and (other_end is None or latest_start <= other_end)


@dataclass(frozen=True, slots=True)
class DateWindow:
    """An inclusive civil-date range. ``None`` is open-ended. Reversed bounds are empty."""

    start: date
    end: date | None = None

    @property
    def is_empty(self) -> bool:
        return self.end is not None and self.end < self.start

    def contains(self, day: date) -> bool:
        return date_in_window(day, self.start, self.end)

    def overlaps(self, other: DateWindow) -> bool:
        return date_windows_overlap(self.start, self.end, other.start, other.end)

    def days(self) -> Iterator[date]:
        """Yield each day through the end. Open windows cannot be iterated."""
        if self.end is None:
            raise ValueError("Day iteration requires a finite end.")
        for offset in range((self.end - self.start).days + 1):
            yield self.start + timedelta(days=offset)


DateBound = date | models.F | models.Expression


def active_during(queryset, start: DateBound, end: DateBound | None):
    """Rows with validity overlapping the inclusive bounds.

    Pass civil dates or date expressions. An explicit ``None`` end includes
    future windows. Reversed bounds match no rows.
    """
    if end is not None:
        if isinstance(start, date) and isinstance(end, date):
            if DateWindow(start, end).is_empty:
                return queryset.none()
        else:
            # Participant exports compare each assignment with a different outer window.
            queryset = queryset.filter(LessThanOrEqual(start, end))
        queryset = queryset.filter(valid_from__lte=end)
    return queryset.filter(
        models.Q(valid_to__isnull=True)
        | (models.Q(valid_to__gte=start) & models.Q(valid_to__gte=models.F("valid_from")))
    )


def is_active_during(item, start: date, end: date) -> bool:
    """Apply the same inclusive validity window to an already-loaded row."""
    return date_windows_overlap(item.valid_from, item.valid_to, start, end)


def active_on(queryset, day: DateBound):
    """Rows whose validity includes ``day``."""
    return queryset.filter(valid_from__lte=day).filter(
        models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=day)
    )


class ValidityQuerySet(models.QuerySet):
    def active_during(self, start: DateBound, end: DateBound | None):
        return active_during(self, start, end)

    def active_on(self, day: DateBound):
        return active_on(self, day)


@cache
def business_tz() -> ZoneInfo:
    """The timezone every civil date and wall-clock time is read in."""
    return ZoneInfo(settings.TIME_ZONE)


def period_start_dt(day: date) -> datetime:
    """Inclusive UTC lower bound for a civil date: its local midnight.

    Swiss DST changes happen at 02:00/03:00, so local midnight is never
    ambiguous or missing.
    """
    local = datetime(day.year, day.month, day.day, tzinfo=business_tz())
    return local.astimezone(timezone.utc)


def period_end_exclusive_dt(day: date) -> datetime:
    """Exclusive UTC upper bound for a civil date: the next local midnight."""
    return period_start_dt(day + timedelta(days=1))


def period_window(period_start: date, period_end: date) -> tuple[datetime, datetime]:
    """UTC bounds for a civil-date period: [start 00:00, end+1d 00:00), local.

    Use the half-open helpers above for one-sided ranges. Never use
    ``timestamp__date__`` lookups: they depend on the connection timezone
    instead of these helpers (ADR 0026).
    """
    return period_start_dt(period_start), period_end_exclusive_dt(period_end)


def day_length(day: date) -> timedelta:
    """How long ``day`` is in civil time: 23 h, 24 h or 25 h."""
    return period_end_exclusive_dt(day) - period_start_dt(day)


def civil_date(ts: datetime) -> date:
    """The civil date an instant falls on.

    A naive datetime is refused: every timestamp that reaches this comes from
    the ORM or an importer and is aware, and guessing a zone here is how a
    reading silently moves to the neighbouring day.
    """
    if ts.tzinfo is None:
        raise ValueError(f"civil_date() needs an aware datetime, got {ts!r}.")
    return ts.astimezone(business_tz()).date()


def wall_clock(ts: datetime) -> datetime:
    """An instant as local wall-clock time.

    A naive datetime is returned unchanged: callers that walk synthetic time
    (``tariffs.periods.average_percentage``) already work on a wall clock.
    """
    if ts.tzinfo is None:
        return ts
    return ts.astimezone(business_tz())
