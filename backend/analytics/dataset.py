"""Build analytics rows by time bucket, optional meter and participant, and direction.

Use the billing allocation model (ADR 0013) to split consumption between
local and grid energy and production between local sales and exports.

``Visibility`` limits participants to their own rows, hides the identity of
shared meters and requires a minimum community size for ZEV totals.
``ANALYTICS_MAX_READINGS`` bounds the work per request.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

from allocation.errors import AllocationError, InvalidAllocationInputError
from allocation.read_model import (
    CONSUMPTION,
    PRODUCTION,
    community_allocation_readings,
    community_totals_by_timestamp,
    eligible_participant_shares,
    iter_allocated_readings,
)
from allocation.validity import business_tz, civil_date, period_window
from allocation.windows import AssignmentWindows
from metering.models import READING_DURATIONS, MeterReading, ReadingResolution
from zev.models import AllocationMode, MeteringPoint, Participant

from .policy import min_participants_for_zev_aggregate

GRANULARITIES = ("15min", "hour", "day", "week", "month", "year")
GROUP_BYS = ("metering_point", "participant", "zev")
DIRECTIONS = ("in", "out")
SOURCE_METERING = "metering"

# Longest inclusive span, in days, per granularity. Fine buckets are only useful
# for short windows and produce the most rows per day.
MAX_SPAN_DAYS = {"15min": 14, "hour": 100, "day": 400, "week": 3660, "month": 3660, "year": 3660}

COLUMNS = (
    "bucket_start",
    "metering_point",
    "participant",
    "participant_id",
    "direction",
    "total_kwh",
    "local_kwh",
    "grid_kwh",
    "feed_in_kwh",
    "source",
)

_KWH = Decimal("0.001")
_ZERO = Decimal("0")


class DatasetError(Exception):
    """The request cannot be answered; ``code`` is machine-readable, ``status`` the HTTP status."""

    status = 400

    def __init__(self, message: str, code: str, status: int | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        if status is not None:
            self.status = status


@dataclass(frozen=True)
class SeriesQuery:
    zev: object
    start: date
    end: date  # inclusive
    granularity: str = "day"
    group_by: str = "metering_point"
    directions: frozenset = frozenset(DIRECTIONS)
    participant_id: uuid.UUID | None = None
    metering_point_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Visibility:
    """What a caller may see inside one ZEV.

    ``full``: every row, every name (admin, manager, viewer, or a token scoped to
    the whole ZEV). Otherwise only the rows attributed to ``participant_ids``.
    """

    full: bool
    participant_ids: frozenset = frozenset()

    @property
    def scope(self) -> str:
        return "zev" if self.full else "participant"

    def sees(self, participant_id) -> bool:
        return self.full or participant_id in self.participant_ids


@dataclass
class Series:
    rows: list[dict]
    meta: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Validation of the request against the limits
# ---------------------------------------------------------------------------

def check_span(start: date, end: date, granularity: str) -> None:
    if end < start:
        raise DatasetError("'to' must not be before 'from'.", "invalid_range")
    days = (end - start).days + 1
    limit = MAX_SPAN_DAYS[granularity]
    if days > limit:
        raise DatasetError(
            f"A {granularity} series covers at most {limit} days; the range has {days}. "
            "Narrow the range or choose a coarser granularity.",
            "range_too_large",
        )


def _check_reading_budget(zev, start_dt: datetime, end_dt: datetime) -> None:
    count = MeterReading.objects.filter(
        metering_point__zev=zev, timestamp__gte=start_dt, timestamp__lt=end_dt,
    ).count()
    if count > settings.ANALYTICS_MAX_READINGS:
        raise DatasetError(
            f"The range holds {count} readings, more than the {settings.ANALYTICS_MAX_READINGS} "
            "one request may scan. Narrow the range.",
            "range_too_large",
        )


# ---------------------------------------------------------------------------
# Bucketing (Swiss civil time, ADR 0026)
# ---------------------------------------------------------------------------

def _local_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=business_tz())


def bucket_start(ts: datetime, granularity: str) -> datetime:
    """The start of the bucket ``ts`` falls in, as an aware Europe/Zurich datetime.

    Sub-day buckets are cut on the UTC instant (Zurich's offset is a whole number
    of hours, so the boundaries agree, and the two 02:00 hours of the autumn
    change stay apart); day and coarser buckets follow the civil date, so a DST
    day is a 23 or 25 hour bucket (dashboard ``_bucket_trunc`` does the same).
    """
    tz = business_tz()
    if granularity == "15min":
        utc = ts.astimezone(dt_timezone.utc)
        return utc.replace(minute=utc.minute - utc.minute % 15, second=0, microsecond=0).astimezone(tz)
    if granularity == "hour":
        utc = ts.astimezone(dt_timezone.utc)
        return utc.replace(minute=0, second=0, microsecond=0).astimezone(tz)
    day = civil_date(ts)
    if granularity == "week":
        day -= timedelta(days=day.weekday())
    elif granularity == "month":
        day = day.replace(day=1)
    elif granularity == "year":
        day = day.replace(month=1, day=1)
    return _local_midnight(day)


def _bucket_key(ts: datetime, granularity: str) -> datetime:
    # Two datetimes with the same ZoneInfo compare equal across the autumn
    # fold. Group and sort by instant, then restore the Swiss offset in _row.
    return bucket_start(ts, granularity).astimezone(dt_timezone.utc)


# ---------------------------------------------------------------------------
# Attribution
# ---------------------------------------------------------------------------

def _min_participants(shares_by_date: dict) -> int:
    """The fewest eligible participants on any day that had one."""
    return min((len(day_shares) for day_shares in shares_by_date.values()), default=0)


def _attribute(reading, shares_by_date):
    """``[(participant_id | None, share, community)]`` a reading is attributed to.

    A personal assignment: its holder, in full. A community assignment: each
    eligible participant, by weight. A gap, or a community day with nobody
    eligible: no participant (``None``), so the rows still add up to the ZEV
    totals.
    """
    if reading.holder_id is None:
        return [(None, Decimal("1"), False)]
    if reading.allocation_mode == AllocationMode.COMMUNITY:
        day_shares = shares_by_date.get(civil_date(reading.timestamp))
        if not day_shares:
            return [(None, Decimal("1"), True)]
        return [(pid, share, True) for pid, share in day_shares.items()]
    return [(reading.holder_id, Decimal("1"), False)]


def _participant_names(participant_ids) -> dict:
    ids = {pid for pid in participant_ids if pid is not None}
    if not ids:
        return {}
    return {
        participant.id: participant.full_name
        for participant in Participant.objects.filter(id__in=ids).select_related("party")
    }


# ---------------------------------------------------------------------------
# The series
# ---------------------------------------------------------------------------

def build_series(query: SeriesQuery, visibility: Visibility) -> Series:
    zev = query.zev
    check_span(query.start, query.end, query.granularity)
    if query.participant_id is not None and not visibility.sees(query.participant_id):
        raise DatasetError("You may only query your own data.", "participant_not_visible", 403)

    start_dt, end_dt = period_window(query.start, query.end)
    _check_reading_budget(zev, start_dt, end_dt)

    try:
        if query.group_by == "zev":
            rows = _zev_rows(query, visibility, start_dt, end_dt)
        else:
            rows = _attributed_rows(query, visibility, start_dt, end_dt)
    except AllocationError as exc:
        raise DatasetError(
            "The readings of this range are inconsistent, so they cannot be split reliably "
            f"({exc}). Check the data quality page.",
            "inconsistent_readings",
            422,
        ) from exc

    if len(rows) > settings.ANALYTICS_MAX_ROWS:
        raise DatasetError(
            f"The series has {len(rows)} rows, more than the {settings.ANALYTICS_MAX_ROWS} one request "
            "may return. Narrow the range or choose a coarser granularity or grouping.",
            "too_many_rows",
        )

    meta = {
        "zev": str(zev.pk),
        "scope": visibility.scope,
        "from": query.start.isoformat(),
        "to": query.end.isoformat(),
        "granularity": query.granularity,
        "group_by": query.group_by,
        "timezone": str(business_tz()),
        "row_count": len(rows),
    }
    return Series(rows=rows, meta=meta)


def _accumulate(acc: dict, key: tuple, total: Decimal, local: Decimal, other: Decimal) -> None:
    cell = acc.get(key)
    if cell is None:
        acc[key] = [total, local, other]
    else:
        cell[0] += total
        cell[1] += local
        cell[2] += other


def _kwh(value: Decimal) -> float:
    return float(value.quantize(_KWH, rounding=ROUND_HALF_UP))


class _LoadCoverage:
    """Can this visible consumption row describe a one-hour mean?

    A meter with no readings is unknowable. Each contributing meter must
    cover all four quarters exactly once. Never expose meter IDs or counts.
    """

    _slots = {resolution: duration // timedelta(minutes=15) for resolution, duration in READING_DURATIONS.items()}

    def __init__(self):
        self.hours = {}
        self.daily = set()

    def add(self, participant, meter, ts, resolution):
        if resolution == ReadingResolution.DAILY:
            self.daily.add((participant, civil_date(ts)))
            return
        bucket = ts.replace(minute=0, second=0, microsecond=0)  # UTC, including both autumn hours
        meters = self.hours.setdefault((participant, bucket), {})
        quarters = self._slots.get(resolution)
        if not quarters or ts.minute % 15 or ts.second or ts.microsecond:
            meters[meter] = -1
            return
        # A bit for each quarter. Overlap invalidates this meter for the hour.
        mask = ((1 << quarters) - 1) << (ts.minute // 15)
        previous = meters.get(meter, 0)
        meters[meter] = -1 if previous & mask else previous | mask

    def status(self, participant, bucket) -> str:
        if (participant, civil_date(bucket)) in self.daily:
            return "daily"
        meters = self.hours.get((participant, bucket))
        return "complete" if meters and all(mask == 0b1111 for mask in meters.values()) else "partial"


def _row(bucket, metering_point, participant_id, participant_name, direction, cell, coverage=None) -> dict:
    total, local, other = cell
    row = {
        "bucket_start": bucket.astimezone(business_tz()).isoformat(),
        "metering_point": metering_point,
        "participant": participant_name,
        "participant_id": str(participant_id) if participant_id is not None else None,
        "direction": direction,
        "total_kwh": _kwh(total),
        "local_kwh": _kwh(local),
        # Consumption splits into local and grid, production into local and
        # feed-in; the column that does not apply to a direction is null.
        "grid_kwh": _kwh(other) if direction == "in" else None,
        "feed_in_kwh": _kwh(other) if direction == "out" else None,
        "source": SOURCE_METERING,
    }
    if coverage and direction == "in":
        row["hourly_load_coverage"] = coverage.status(participant_id, bucket)
    return row


def _zev_rows(query: SeriesQuery, visibility: Visibility, start_dt, end_dt) -> list[dict]:
    """ZEV-wide physical totals per bucket and direction."""
    if not visibility.full:
        shares_by_date = eligible_participant_shares(query.zev, query.start, query.end)
        minimum = min_participants_for_zev_aggregate()
        if _min_participants(shares_by_date) < minimum:
            raise DatasetError(
                f"ZEV-wide totals are shown to participants only for communities with at least "
                f"{minimum} participants on every day of the range.",
                "aggregate_suppressed",
                403,
            )

    coverage = None
    if query.granularity == "hour" and "in" in query.directions:
        # Retain resolution before aggregating by timestamp, without a second scan.
        coverage = _LoadCoverage()
        cons_by_ts, prod_by_ts = {}, {}
        readings = community_allocation_readings(query.zev, start_dt, end_dt).order_by().values_list(
            "timestamp", "metering_point_id", "direction", "resolution", "energy_kwh",
        )
        for ts, meter, direction, resolution, energy in readings.iterator(chunk_size=5000):
            if energy < 0:
                raise InvalidAllocationInputError("a reading is negative")
            if direction == "in":
                coverage.add(None, meter, ts, resolution)
            totals = cons_by_ts if direction == "in" else prod_by_ts
            totals[ts] = totals.get(ts, _ZERO) + energy
    else:
        cons_by_ts, prod_by_ts = community_totals_by_timestamp(query.zev, start_dt, end_dt)
    acc: dict = {}
    for ts in cons_by_ts.keys() | prod_by_ts.keys():
        consumed = cons_by_ts.get(ts, _ZERO)
        produced = prod_by_ts.get(ts, _ZERO)
        local = min(consumed, produced)
        bucket = _bucket_key(ts, query.granularity)
        # A recorded zero is an observation. A reading in the other direction
        # alone says nothing about this one.
        if "in" in query.directions and ts in cons_by_ts:
            _accumulate(acc, (bucket, "in"), consumed, local, consumed - local)
        if "out" in query.directions and ts in prod_by_ts:
            _accumulate(acc, (bucket, "out"), produced, local, produced - local)

    return [
        _row(bucket, None, None, None, direction, cell, coverage)
        for (bucket, direction), cell in sorted(acc.items(), key=lambda item: (item[0][0], item[0][1]))
    ]


def _metering_points_needed(query: SeriesQuery, visibility: Visibility, windows: AssignmentWindows) -> set | None:
    """The meters that can end up in a row, or ``None`` for all, including unassigned ones."""
    if query.participant_id is not None:
        needed = windows.metering_points_of({query.participant_id})
    elif not visibility.full:
        needed = windows.metering_points_of(visibility.participant_ids)
    else:
        needed = None
    if query.metering_point_id is None:
        return needed
    return {query.metering_point_id} if needed is None else needed & {query.metering_point_id}


def _attributed_rows(query: SeriesQuery, visibility: Visibility, start_dt, end_dt) -> list[dict]:
    zev = query.zev
    windows = AssignmentWindows.for_zev(zev, query.start, query.end)
    metering_point_ids = _metering_points_needed(query, visibility, windows)
    shares_by_date = eligible_participant_shares(zev, query.start, query.end)
    # Every reading counts in the totals below, also one of a meter that is not split here.
    if community_allocation_readings(zev, start_dt, end_dt).filter(energy_kwh__lt=0).exists():
        raise InvalidAllocationInputError("a reading is negative")
    cons_by_ts, prod_by_ts = community_totals_by_timestamp(zev, start_dt, end_dt)
    by_meter = query.group_by == "metering_point"
    coverage = _LoadCoverage() if query.granularity == "hour" and not by_meter and "in" in query.directions else None

    kinds = []
    if "in" in query.directions:
        kinds.append((CONSUMPTION, "in"))
    if "out" in query.directions:
        kinds.append((PRODUCTION, "out"))

    acc: dict = {}
    bucket_cache: dict = {}
    for kind, direction in kinds:
        for reading in iter_allocated_readings(
            zev, start_dt, end_dt, kind=kind, windows=windows,
            consumption_by_ts=cons_by_ts, production_by_ts=prod_by_ts,
            metering_point_ids=metering_point_ids,
        ):
            if kind == CONSUMPTION:
                local, other = reading.split.local_kwh, reading.split.grid_kwh
            else:
                local, other = reading.split.local_sold_kwh, reading.split.exported_kwh

            ts = reading.timestamp
            bucket = bucket_cache.get(ts)
            if bucket is None:
                bucket = bucket_cache[ts] = _bucket_key(ts, query.granularity)

            for participant_id, share, community in _attribute(reading, shares_by_date):
                if not visibility.sees(participant_id):
                    continue
                if query.participant_id is not None and participant_id != query.participant_id:
                    continue
                if not visibility.full and community and query.metering_point_id is not None:
                    # A share of a meter somebody else holds is not addressable by that meter.
                    continue
                # A community share of another participant's meter is never tied to that
                # meter for a participant: the identifier would name a neighbour's connection.
                meter = reading.metering_point_id if by_meter and (visibility.full or not community) else None
                if coverage and direction == "in":
                    coverage.add(participant_id, reading.metering_point_id, ts, reading.reading_resolution)
                _accumulate(
                    acc, (bucket, meter, participant_id, direction),
                    reading.energy_kwh * share, local * share, other * share,
                )

    meter_ids = {
        mp_id: meter_id
        for mp_id, meter_id in MeteringPoint.objects.filter(
            id__in={key[1] for key in acc if key[1] is not None}
        ).values_list("id", "meter_id")
    }
    names = _participant_names(key[2] for key in acc)

    def sort_key(item):
        bucket, meter, participant_id, direction = item[0]
        return (bucket, meter_ids.get(meter) or "", names.get(participant_id) or "", str(participant_id), direction)

    return [
        _row(bucket, meter_ids.get(meter), participant_id, names.get(participant_id), direction, cell, coverage)
        for (bucket, meter, participant_id, direction), cell in sorted(acc.items(), key=sort_key)
    ]
