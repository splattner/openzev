"""Check the physical ZEV pool before publishing an energy split."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db import connection, transaction
from django.db.models import Min, Q, Sum

from allocation.errors import AllocationError, InvalidAllocationInputError, OverlappingAssignmentWindowsError
from allocation.read_model import community_allocation_readings
from allocation.validity import civil_date
from .models import ReadingResolution


@contextmanager
def reading_snapshot():
    """Keep pool totals and their contributors on the same version during an import."""
    if connection.in_atomic_block:
        # A caller that owns the transaction also owns its isolation level.
        yield
        return
    with transaction.atomic():
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        yield


class InsufficientResolution(AllocationError):
    """The requested buckets are smaller than a measured interval."""


class IncompatibleIntervals(InvalidAllocationInputError):
    """The pool has no common measurement interval for a civil day."""


class NegativeReading(InvalidAllocationInputError):
    """An individual reading is negative, even if the sum is positive."""


def analysis_error(exc: AllocationError) -> dict:
    # Never expose another holder's meter, assignment dates or energy.
    if isinstance(exc, InsufficientResolution):
        return {
            "code": "insufficient_resolution",
            "detail": "Choose a time scale at least as long as the measurement interval.",
        }
    if isinstance(exc, IncompatibleIntervals):
        reason, detail = "interval", "Check that all meters use the same supported measurement interval and start times each day."
    elif isinstance(exc, NegativeReading):
        reason, detail = "negative", "A reading is negative. Check the values and directions in the import."
    elif isinstance(exc, OverlappingAssignmentWindowsError):
        reason, detail = "assignment", "Meter assignments overlap. Check their start and end dates."
    else:
        return {"code": "inconsistent_readings", "detail": "The split is inconsistent. Check the meter readings."}
    return {"code": "inconsistent_readings", "detail": detail, "params": {"reason": reason}}


class DailyIntervals:
    """One pass over the same rows used for totals, one interval per Swiss day and ZEV."""

    def __init__(self):
        self.by_day = {}
        self.daily_starts = {}

    def add(self, day, resolution, minimum=0, *, timestamp=None):
        if minimum < 0:
            raise NegativeReading("energy_kwh must be non-negative")
        if self.by_day.setdefault(day, resolution) != resolution:
            raise IncompatibleIntervals()
        # A daily import can start at either Swiss or UTC midnight.
        if resolution == ReadingResolution.DAILY and self.daily_starts.setdefault(day, timestamp) != timestamp:
            raise IncompatibleIntervals()

    def check(self, granularity):
        resolutions = set(self.by_day.values())
        if not resolutions.issubset(ReadingResolution.values):
            raise IncompatibleIntervals()
        if (granularity == "hour" and ReadingResolution.DAILY in resolutions) or (
            granularity == "15min" and resolutions - {ReadingResolution.FIFTEEN_MIN}
        ):
            raise InsufficientResolution()


@dataclass(frozen=True)
class AnalysisTotals:
    consumption: dict[datetime, Decimal]
    production: dict[datetime, Decimal]
    has_daily: bool


def analysis_totals_by_timestamp(zev, start_dt, end_dt, granularity) -> AnalysisTotals:
    return analysis_totals(community_allocation_readings(zev, start_dt, end_dt), granularity)


def analysis_totals(readings, granularity) -> AnalysisTotals:
    rows = (
        readings.values("timestamp", "resolution")
        .annotate(
            consumed_kwh=Sum("energy_kwh", filter=Q(direction="in")),
            produced_kwh=Sum("energy_kwh", filter=Q(direction="out")),
            minimum=Min("energy_kwh"),
        )
        .order_by()
    )
    intervals = DailyIntervals()
    consumption, production = {}, {}
    for row in rows.iterator(chunk_size=2000):
        ts = row["timestamp"]
        intervals.add(civil_date(ts), row["resolution"], row["minimum"], timestamp=ts)
        if row["consumed_kwh"] is not None:
            consumption[ts] = row["consumed_kwh"]
        if row["produced_kwh"] is not None:
            production[ts] = row["produced_kwh"]
    intervals.check(granularity)
    return AnalysisTotals(consumption, production, ReadingResolution.DAILY in intervals.by_day.values())
