"""Physical quarter-hour roster shared by settlement, readiness and gap downloads."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from django.conf import settings
from rest_framework import serializers

from allocation.read_model import CONSUMPTION_METER_TYPES, PRODUCTION_METER_TYPES, community_allocation_readings
from allocation.validity import DateWindow, business_tz, period_window
from zev.models import MeteringPoint, MeteringPointAssignment

from .models import MeterOperatingDay, ReadingDirection, ReadingResolution

QUARTER = timedelta(minutes=15)
MERGED = "autumn-hour-merged"


def aligned(ts):
    return not (ts.minute % 15 or ts.second or ts.microsecond)


class OperatingDaySerializer(serializers.ModelSerializer):
    class Meta:
        model = MeterOperatingDay
        fields = ("start", "end", "operator_ref")

    def validate(self, attrs):
        lower, upper = period_window(self.context["day"], self.context["day"])
        for key in ("start", "end"):
            try:
                aware = datetime.fromisoformat(str(self.initial_data[key])).tzinfo is not None
            except ValueError:
                aware = False
            if not aware:
                raise serializers.ValidationError({key: "Include the UTC offset."})
            attrs[key] = attrs[key].astimezone(UTC)
        if not lower <= attrs["start"] < attrs["end"] <= upper:
            raise serializers.ValidationError("Use a nonempty interval within the Swiss day.")
        return attrs


@dataclass
class PoolDay:
    tariff: object
    estimates: set = field(default_factory=set)
    problems: dict = field(default_factory=dict)
    meters: set = field(default_factory=set)
    examples: dict = field(default_factory=dict)
    failure_count: int = 0

    def problem(self, code, ts, meter="", direction="", cause=None):
        self.failure_count += 1
        key = (cause or code, meter, direction)
        if len(self.examples) < 8:
            self.examples.setdefault(key, ts)
        if code not in self.problems or ts < self.problems[code][0]:
            self.problems[code] = (ts, meter, direction)


def check_pool(zev, days, *, missing=None):
    """One ordered cursor, one day of slots, bounded examples per day."""
    if not days:
        return {}
    first, last = min(days), max(days)
    roster = defaultdict(set)
    points = dict((pk, (name, kind)) for pk, name, kind in
                  MeteringPoint.objects.filter(zev=zev).values_list("pk", "meter_id", "meter_type"))
    for pk, start, end in MeteringPointAssignment.objects.filter(
        metering_point__zev=zev,
    ).active_during(first, last).values_list("metering_point_id", "valid_from", "valid_to"):
        for day in DateWindow(max(first, start), min(end or last, last)).days():
            roster[day].add(pk)
    windows = {}
    for row in MeterOperatingDay.objects.filter(metering_point__zev=zev, date__range=(first, last)):
        roster[row.date].add(row.metering_point_id)
        windows[row.metering_point_id, row.date] = row.start, row.end

    result = {}
    rows = community_allocation_readings(zev, *period_window(first, last)).order_by("timestamp").values_list(
        "timestamp", "metering_point_id", "direction", "energy_kwh", "resolution", "condition", "estimate_ref",
    )
    with closing(rows.iterator(chunk_size=5000)) as stream:
        row = next(stream, None)
        for day in sorted(days):
            report = result[day] = PoolDay(days[day])
            start, end = period_window(day, day)
            actual = defaultdict(set)
            while row and row[0] < end:
                ts, pk, direction, energy, resolution, condition, ref = row
                row = next(stream, None)
                if ts < start:
                    continue
                roster[day].add(pk)
                actual[pk, direction].add(ts)
                name = points[pk][0]
                if energy < 0:
                    report.problem("negative", ts, name, direction)
                if resolution != ReadingResolution.FIFTEEN_MIN:
                    report.problem("supply_demand_resolution", ts, name, direction)
                if not aligned(ts):
                    report.problem("supply_demand_alignment", ts, name, direction)
                if ref or condition == "56":
                    report.estimates.add(ts)
            for direction, kinds in ((ReadingDirection.IN, CONSUMPTION_METER_TYPES),
                                     (ReadingDirection.OUT, PRODUCTION_METER_TYPES)):
                channel = sorted((pk for pk in roster[day] if points[pk][1] in kinds), key=lambda pk: points[pk][0])
                if not channel:
                    report.problem("supply_demand_incomplete", start, direction=direction, cause="supply_no_channel")
                for pk in channel:
                    report.meters.add(pk)
                    name = points[pk][0]
                    lower, upper = windows.get((pk, day), (start, end))
                    slots = actual[pk, direction]
                    # Aligned, unique starts inside this half-open day exhaust the grid at this count.
                    if (lower, upper) == (start, end) and not report.problems and len(slots) == (end - start) // QUARTER:
                        continue
                    ts = start
                    while ts < end:
                        required = lower < ts + QUARTER and upper > ts
                        if required != (ts in slots):
                            report.problem("supply_demand_incomplete", ts, name, direction,
                                           "supply_missing" if required else "supply_outside")
                            if missing and required:
                                missing(pk, name, ts, direction)
                        ts += QUARTER
    return result


def supply_days(zev, tariffs, first, last):
    days = {}
    for t in tariffs:
        if t.billing_mode == "supply_demand":
            start, end = max(first, t.valid_from), min(last, t.valid_to or last)
            if start <= end:
                days.update(dict.fromkeys(DateWindow(start, end).days(), t))
    return check_pool(zev, days)


def missing_csv(zev, first, last):
    import csv
    from tempfile import SpooledTemporaryFile
    from django.http import FileResponse

    limit = getattr(settings, "IMPORT_MAX_ROWS", 200_000)
    output = SpooledTemporaryFile(max_size=1024 * 1024)
    count = 0
    zone = business_tz()

    class EncodedWriter:
        def write(self, line):
            output.write(line.encode("utf-8"))

    writer = csv.writer(EncodedWriter())

    def emit(pk, name, ts, direction):
        nonlocal count
        if count >= limit:
            raise serializers.ValidationError({"code": "missing_slots_limit"})
        writer.writerow([name, ts.astimezone(zone).isoformat(), direction, ""])
        count += 1

    try:
        writer.writerow(["meter_id", "timestamp", "direction", "energy_kwh"])
        check_pool(zev, dict.fromkeys(DateWindow(first, last).days()), missing=emit)
        output.seek(0)
        return FileResponse(output, as_attachment=True, filename="missing-slots.csv", content_type="text/csv")
    except Exception:
        output.close()
        raise
