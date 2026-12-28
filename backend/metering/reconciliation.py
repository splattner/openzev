"""Read-only physical balance, calculated before participant allocation (ADRs 0013, 0026)."""

from collections import Counter
from dataclasses import dataclass, fields
from decimal import Decimal

from allocation.read_model import community_allocation_readings
from allocation.validity import DateWindow, day_length, period_window
from zev.models import MeteringPointType

from .boundary import INTERVAL
from .importers.sdatch_importer import CONDITION_ESTIMATED
from .models import BoundaryReading, GridQuality, ReadingDirection, ReadingResolution

# Warn only when a complete comparison exceeds both limits. The report returns them for display.
WARNING_PCT = Decimal(2)
WARNING_KWH = Decimal(1)


def _residual(incoming, outgoing, consumption, production):
    return (incoming - outgoing) - (consumption - production)


@dataclass
class InternalTotals:
    consumption_kwh: Decimal = Decimal(0)
    production_kwh: Decimal = Decimal(0)
    complete: bool = True


@dataclass
class Balance:
    expected: int = 0
    matched: int = 0
    missing_boundary: int = 0
    missing_internal: int = 0
    invalid: int = 0
    estimated: int = 0
    import_kwh: Decimal = Decimal(0)
    export_kwh: Decimal = Decimal(0)
    consumption_kwh: Decimal = Decimal(0)
    production_kwh: Decimal = Decimal(0)
    absolute_residual_kwh: Decimal = Decimal(0)

    @property
    def residual(self):
        return _residual(self.import_kwh, self.export_kwh, self.consumption_kwh, self.production_kwh)

    def add_day(self, day):
        for field in fields(self):
            setattr(self, field.name, getattr(self, field.name) + getattr(day, field.name))

    def as_dict(self):
        throughput = self.import_kwh + self.export_kwh
        complete = self.matched == self.expected and self.expected > 0
        numerator = 100 * abs(self.residual)
        return {
            "expected": self.expected, "matched": self.matched,
            "missing_boundary": self.missing_boundary, "missing_internal": self.missing_internal,
            "invalid": self.invalid, "estimated": self.estimated,
            "import_kwh": str(self.import_kwh) if self.matched else None,
            "export_kwh": str(self.export_kwh) if self.matched else None,
            "consumption_kwh": str(self.consumption_kwh) if self.matched else None,
            "production_kwh": str(self.production_kwh) if self.matched else None,
            "residual_kwh": str(self.residual) if self.matched else None,
            "absolute_residual_kwh": str(self.absolute_residual_kwh) if self.matched else None,
            "deviation_pct": str(numerator / throughput) if complete and throughput else None,
            "warning": complete and abs(self.residual) > WARNING_KWH and numerator > WARNING_PCT * throughput,
        }


def _expected_streams(points, day):
    streams = {}
    for point in points:
        profile = getattr(point, "reconciliation_profile", None)
        if profile and ((profile.valid_from and day < profile.valid_from)
                        or (profile.valid_to and day > profile.valid_to)):
            continue
        paired = point.meter_type == MeteringPointType.BIDIRECTIONAL and not (profile and profile.signed)
        streams[point.meter_id] = 2 if paired else 1
    return streams


def _quarters(rows, first, stop):
    """Include off-grid values in their quarter so a shifted reading invalidates the slot."""
    row = next(rows, None)
    ts = first
    while ts < stop:
        end = ts + INTERVAL
        records = []
        while row is not None and row[0] < end:
            records.append(row)
            row = next(rows, None)
        yield ts, records
        ts = end


def _compare_slot(day, totals, ts, grid, internal, streams, missing_ids, invalid_ids, direction_gaps):
    # One row per (point, direction, instant) is unique in MeterReading. Only
    # signed series may switch directions without supplying a second value.
    seen = Counter()
    consumption = production = Decimal(0)
    estimated = False
    invalid = False
    for stamp, point, direction, energy, resolution, condition in internal:
        seen[point] += 1
        if (stamp != ts or resolution != ReadingResolution.FIFTEEN_MIN or energy < 0
                or seen[point] > streams.get(point, 0)):
            invalid_ids.add(point)
            invalid = True
        if direction == ReadingDirection.IN:
            consumption += energy
        else:
            production += energy
        estimated |= condition == CONDITION_ESTIMATED
    missing = not streams or seen != streams
    # A statement-total check needs every internal quarter, even without a grid file.
    if not invalid and not missing:
        totals.consumption_kwh += consumption
        totals.production_kwh += production
    else:
        totals.complete = False
    if invalid or len(grid) > 1 or any(row[0] != ts for row in grid):
        day.invalid += 1
        return
    if missing:
        missing_ids.update(point for point, count in streams.items() if seen[point] < count)
        for _, point, direction, *_ in internal:
            if streams[point] == 2 and seen[point] == 1:
                absent = "OUT" if direction == ReadingDirection.IN else "IN"
                direction_gaps.setdefault(point, set()).add(absent)
    if missing or not grid:
        day.missing_boundary += int(not grid)
        day.missing_internal += int(missing)
        return

    _, _, incoming, outgoing, quality = grid[0]
    day.matched += 1
    day.estimated += int(estimated or quality == GridQuality.REPLACEMENT)
    day.import_kwh += incoming
    day.export_kwh += outgoing
    day.consumption_kwh += consumption
    day.production_kwh += production
    day.absolute_residual_kwh += abs(_residual(incoming, outgoing, consumption, production))


def reconcile_period(zev, start, end):
    """Compare one quarter at a time over two ordered query iterators."""
    first, stop = period_window(start, end)
    points = list(zev.metering_points.select_related("reconciliation_profile"))
    boundary = BoundaryReading.objects.filter(
        meter__zev=zev, current=True, timestamp__gte=first, timestamp__lt=stop,
    ).order_by("timestamp").values_list("timestamp", "meter__meter_id", "import_kwh", "export_kwh", "quality")
    internal = community_allocation_readings(zev, first, stop).order_by("timestamp").values_list(
        "timestamp", "metering_point__meter_id", "direction", "energy_kwh", "resolution", "condition",
    )
    grid_rows = _quarters(boundary.iterator(), first, stop)
    internal_rows = _quarters(internal.iterator(), first, stop)
    total = Balance()
    totals = InternalTotals()
    days = []
    for date in DateWindow(start, end).days():
        streams = _expected_streams(points, date)
        day = Balance(expected=day_length(date) // INTERVAL)
        meters, missing, invalid = set(), set(), set()
        direction_gaps = {}
        first_gap = None
        for _ in range(day.expected):
            ts, grid = next(grid_rows)
            _, records = next(internal_rows)
            meters.update(row[1] for row in grid)
            if not grid and first_gap is None:
                first_gap = ts.isoformat()
            _compare_slot(day, totals, ts, grid, records, streams, missing, invalid, direction_gaps)
        days.append({
            "date": date.isoformat(), "meter_ids": sorted(meters), "first_grid_gap": first_gap,
            "missing_directions": {point: sorted(values) for point, values in direction_gaps.items()},
            "missing_meter_ids": sorted(missing), "invalid_meter_ids": sorted(invalid), **day.as_dict(),
        })
        total.add_day(day)
    return {
        "days": days, "total": total.as_dict(),
        "threshold_pct": str(WARNING_PCT), "minimum_kwh": str(WARNING_KWH),
        "internal": {
            "consumption_kwh": str(totals.consumption_kwh),
            "production_kwh": str(totals.production_kwh),
        } if totals.complete else None,
    }
